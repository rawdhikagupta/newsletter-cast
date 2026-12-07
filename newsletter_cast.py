"""newsletter-cast: read today's newsletters from your inbox, summarize them
with Claude, and play the summary on a Google Home / Nest speaker."""

import argparse
import email
import email.policy
import imaplib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import urllib.request
from datetime import date, timedelta
from functools import partial
from html.parser import HTMLParser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

MODEL = "claude-opus-5-5"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()

SYSTEM_PROMPT = """You turn a batch of newsletter emails into a short morning \
briefing that will be read aloud by a smart speaker.

- Plain spoken English only: no markdown, bullet symbols, URLs, or emoji.
- Open with one sentence saying how many newsletters there are today, using \
the count given in the input.
- Group related stories across newsletters; lead with the most important.
- When you name a source, use only a sender from the input's "from" fields.
- Skip ads, sponsor blurbs, referral programs, and unsubscribe text.
- Keep it under 400 words (about three minutes spoken)."""

NOTES_PROMPT = """Summarize this one newsletter as 3 to 6 short plain-text \
sentences covering its main stories. Skip ads, sponsors, and unsubscribe text. \
Output only the sentences."""

# Small local models have small context windows; ~24k chars ≈ 6k tokens.
LOCAL_MAX_CHARS = 24_000


# ---------- email ----------

class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts, self._skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "head"):
            self._skip += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style", "head") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def html_to_text(html):
    p = _TextExtractor()
    p.feed(html)
    return " ".join(" ".join(p.parts).split())


def imap_date(d):
    # IMAP needs English month names regardless of locale, so no strftime("%b").
    return f"{d.day:02d}-{MONTHS[d.month - 1]}-{d.year}"


def is_newsletter(msg, senders=()):
    """Explicit sender list wins; otherwise anything with List-Unsubscribe."""
    if senders:
        sender = (msg.get("From") or "").lower()
        return any(s in sender for s in senders)
    return msg.get("List-Unsubscribe") is not None


def message_text(msg):
    part = msg.get_body(preferencelist=("plain", "html"))
    if part is None:
        return ""
    body = part.get_content()
    return html_to_text(body) if part.get_content_subtype() == "html" else body.strip()


def fetch_newsletters(host, user, password, folder="INBOX", days=1, senders=()):
    since = imap_date(date.today() - timedelta(days=days))
    out = []
    with imaplib.IMAP4_SSL(host) as imap:
        imap.login(user, password)
        imap.select(f'"{folder}"', readonly=True)  # never marks mail as read
        if senders:
            # Let the server filter by sender (substring match, same as is_newsletter)
            # instead of downloading every email in the window.
            nums = set()
            for s in senders:
                _, data = imap.search(None, "SINCE", since, "FROM", f'"{s}"')
                nums.update(data[0].split())
            nums = sorted(nums, key=int)
        else:
            _, data = imap.search(None, "SINCE", since)
            nums = data[0].split()
        for num in nums:
            _, msg_data = imap.fetch(num, "(BODY.PEEK[])")
            msg = email.message_from_bytes(msg_data[0][1], policy=email.policy.default)
            if is_newsletter(msg, senders):
                sender = msg["From"].addresses[0] if msg["From"] and msg["From"].addresses else None
                out.append({"from": (sender.display_name or sender.addr_spec) if sender else "unknown",
                            "subject": str(msg["Subject"]),
                            "body": message_text(msg)})
    return out


# ---------- summarize ----------

def as_xml(n, body=None):
    return f"<newsletter from=\"{n['from']}\" subject=\"{n['subject']}\">\n{body or n['body']}\n</newsletter>"


def summarize(newsletters):
    if os.environ.get("ANTHROPIC_API_KEY"):
        return summarize_claude(newsletters)
    return summarize_local(newsletters)


def ollama_chat(system, user):
    host = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
    body = json.dumps({
        "model": os.environ.get("OLLAMA_MODEL", "llama3.2:3b"),
        "stream": False,
        # temperature 0: small models invent names and facts at the default
        "options": {"num_ctx": 8192, "temperature": 0},
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
    }).encode()
    req = urllib.request.Request(f"{host}/api/chat", body, {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            return json.load(r)["message"]["content"].strip()
    except urllib.error.URLError as e:
        sys.exit(f"Can't reach Ollama at {host} ({e.reason}). Is it running? Try: ollama serve")


def summarize_local(newsletters):
    """Map-reduce: one short note per newsletter, then one briefing from the notes,
    so each call fits a small model's context window."""
    notes = []
    for n in newsletters:
        body = n["body"]
        if len(body) > LOCAL_MAX_CHARS:
            print(f"Note: trimming long newsletter {n['subject']!r} to {LOCAL_MAX_CHARS} chars for the local model.")
            body = body[:LOCAL_MAX_CHARS]
        notes.append(as_xml(n, ollama_chat(NOTES_PROMPT, as_xml(n, body))))
    return ollama_chat(SYSTEM_PROMPT, batch_text(newsletters, notes))


def batch_text(newsletters, parts):
    # Small models miscount, so state the count instead of asking for it.
    return f"Newsletter count: {len(newsletters)}\n\n" + "\n\n".join(parts)


def summarize_claude(newsletters):
    import anthropic

    batch = batch_text(newsletters, [as_xml(n) for n in newsletters])
    resp = anthropic.Anthropic().beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",  # retry on another model if this one declines
        output_config={"effort": "medium"},
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": batch}],
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError("Claude declined to summarize this batch.")
    return "".join(b.text for b in resp.content if b.type == "text").strip()


# ---------- speak ----------

def lan_ip():
    # UDP "connect" sends nothing; it just picks the outbound interface.
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]


def same_name(a, b):
    # Phones name devices with curly apostrophes (Radhika’s); people type straight ones.
    norm = lambda s: s.replace("’", "'").replace("‘", "'").casefold().strip()
    return norm(a) == norm(b)


def text_to_mp3(text, path, speed=1.0):
    from gtts import gTTS

    if speed == 1.0:
        gTTS(text, lang="en").save(path)
        return
    raw = path + ".raw.mp3"
    gTTS(text, lang="en").save(raw)
    change_speed(raw, path, speed)
    os.remove(raw)


def find_ffmpeg():
    # launchd/cron jobs get a bare PATH without Homebrew, so check its usual homes too.
    for candidate in (shutil.which("ffmpeg"), "/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg"):
        if candidate and os.path.exists(candidate):
            return candidate
    sys.exit("TTS_SPEED needs ffmpeg (brew install ffmpeg), or set TTS_SPEED=1.")


def change_speed(src, dst, speed):
    """Speed up or slow down speech without changing pitch (ffmpeg atempo)."""
    if not 0.5 <= speed <= 2.0:
        sys.exit(f"TTS_SPEED must be between 0.5 and 2.0, got {speed}.")
    subprocess.run(
        [find_ffmpeg(), "-v", "error", "-y", "-i", src, "-filter:a", f"atempo={speed}", dst],
        check=True,
    )


def cast_mp3(path, device_name, port=8765, host=None):
    import pychromecast

    directory, filename = os.path.split(path)
    fetched_by = []

    class Handler(SimpleHTTPRequestHandler):
        def log_message(self, fmt, *args):  # record who downloaded the audio, quietly
            fetched_by.append(self.client_address[0])

    class Server(ThreadingHTTPServer):
        def handle_error(self, request, client_address):
            pass  # clients hanging up mid-file (seeking, closing) is normal for audio

    server = Server(("", port), partial(Handler, directory=directory))
    threading.Thread(target=server.serve_forever, daemon=True).start()

    print("Looking for the speaker...")
    browser = cast = None
    try:
        # Discovery is flaky on some networks; a couple of retries is usually enough.
        for _ in range(3):
            if browser:
                browser.stop_discovery()
            # known_hosts asks that IP directly, for networks where multicast discovery fails.
            casts, browser = pychromecast.get_chromecasts(known_hosts=[host] if host else None)
            matches = [c for c in casts if same_name(c.cast_info.friendly_name, device_name)]
            if host and not matches and casts:
                matches = casts  # an explicit IP wins over the name
            if matches:
                break
        else:
            found = ", ".join(c.cast_info.friendly_name for c in casts) or "none"
            hint = "" if casts else (
                " If `ping <speaker IP>` says 'No route to host', macOS is blocking this app:"
                " allow it under System Settings > Privacy & Security > Local Network."
            )
            sys.exit(f"No Google Home named {device_name!r} on this network (found: {found}).{hint}")

        cast = matches[0]
        print(f"Connecting to {cast.cast_info.friendly_name} ({cast.cast_info.host})...")
        cast.wait(timeout=20)
        if not cast.socket_client.is_connected:
            sys.exit("Found the speaker but couldn't connect to it within 20s.")
        if cast.status:
            muted = " (MUTED)" if cast.status.volume_muted else ""
            print(f"Speaker volume: {cast.status.volume_level:.0%}{muted}")

        # A stuck session from an earlier run swallows new requests, so start clean.
        if cast.app_id and not cast.is_idle:
            print(f"Closing what's already open on the speaker ({cast.app_display_name})...")
            cast.quit_app()
            time.sleep(2)

        url = f"http://{lan_ip()}:{port}/{filename}"
        print(f"Asking it to play {url} ...")
        mc = cast.media_controller
        # BUFFERED, not the default LIVE: it's a finite file, and Home Minis stall on LIVE.
        mc.play_media(url, "audio/mpeg", stream_type="BUFFERED", title="Newsletter briefing")
        try:
            mc.block_until_active(timeout=20)
        except Exception:
            pass
        if not mc.is_active:
            sys.exit("The speaker accepted the connection but never started playing. "
                     "It may not be able to reach this Mac at " + url)

        # ponytail: polling, switch to a status listener if this ever needs to be responsive
        # Only trust status that is about *our* file, not a leftover session.
        ours = lambda: mc.status.content_id == url
        deadline = time.time() + 20
        while not (ours() and mc.status.player_state in ("PLAYING", "BUFFERING")) and time.time() < deadline:
            time.sleep(0.5)
        if not (ours() and mc.status.player_state in ("PLAYING", "BUFFERING")):
            sys.exit(
                "The speaker never started playing.\n"
                f"  player state: {mc.status.player_state}, idle reason: {mc.status.idle_reason}, "
                f"loaded: {mc.status.content_id}\n"
                f"  speaker downloaded the audio from {url}: {'yes' if fetched_by else 'NO'}"
            )
        print("Playing...")
        last, buffering_since = None, None
        while mc.status.player_state in ("PLAYING", "BUFFERING"):
            state = mc.status.player_state
            if state != last:
                pos = mc.status.current_time or 0
                print(f"  speaker: {state} at {pos:.0f}s, audio downloaded by: {', '.join(sorted(set(fetched_by))) or 'nobody yet'}")
                last = state
            if state == "BUFFERING":
                buffering_since = buffering_since or time.time()
                if time.time() - buffering_since > 30:
                    mc.stop()
                    sys.exit(
                        "The speaker has been buffering for 30s without playing.\n"
                        f"  speaker downloaded the audio from {url}: {'yes' if fetched_by else 'NO'}\n"
                        + ("  It never reached this Mac: check the Mac's firewall and that nothing "
                           "else uses port 8765." if not fetched_by else "")
                    )
            else:
                buffering_since = None
            time.sleep(1)
        if mc.status.idle_reason == "ERROR":
            sys.exit("The speaker reported an error playing the audio.")
        print("Done.")
    finally:
        # Never leave a stuck session behind for the next run (Ctrl+C included).
        if cast is not None and not cast.is_idle:
            try:
                cast.quit_app()
            except Exception:
                pass
        if browser:
            browser.stop_discovery()
        server.shutdown()


# ---------- cli ----------

def env(name, default=None):
    value = os.environ.get(name, default)
    if value is None:
        sys.exit(f"Missing environment variable {name} (see README).")
    return value


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run", action="store_true", help="print the summary, don't cast")
    ap.add_argument("--save", metavar="FILE.mp3", help="also keep the audio file")
    ap.add_argument("--say", metavar="TEXT", help="skip email and summarizing; just speak TEXT (speaker test)")
    args = ap.parse_args()

    if args.say:
        return speak(args.say, args.save)

    senders = [s.strip().lower() for s in os.environ.get("NEWSLETTER_SENDERS", "").split(",") if s.strip()]
    newsletters = fetch_newsletters(
        host=env("IMAP_HOST", "imap.gmail.com"),
        user=env("IMAP_USER"),
        password=env("IMAP_PASSWORD"),
        folder=env("IMAP_FOLDER", "INBOX"),
        days=int(env("LOOKBACK_DAYS", "1")),
        senders=senders,
    )
    if not newsletters:
        print("No newsletters found.")
        return

    print(f"Summarizing {len(newsletters)} newsletter(s)...")
    summary = summarize(newsletters)
    print(wrap(summary))
    if not args.dry_run:
        speak(summary, args.save)


def wrap(text):
    """Wrap each paragraph at word boundaries to the terminal width (for reading, not speech)."""
    width = min(shutil.get_terminal_size().columns, 100)
    return "\n".join(textwrap.fill(line, width) if line else "" for line in text.splitlines())


def speak(text, save=None):
    with tempfile.TemporaryDirectory() as tmp:
        mp3 = save or os.path.join(tmp, "briefing.mp3")
        text_to_mp3(text, mp3, speed=float(os.environ.get("TTS_SPEED", "1.0")))
        cast_mp3(os.path.abspath(mp3), env("CAST_DEVICE"), host=os.environ.get("CAST_HOST"))


if __name__ == "__main__":
    main()
