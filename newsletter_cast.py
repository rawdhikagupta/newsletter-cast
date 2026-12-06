"""newsletter-cast: read today's newsletters from your inbox, summarize them
with Claude, and play the summary on a Google Home / Nest speaker."""

import argparse
import email
import email.policy
import imaplib
import os
import socket
import sys
import tempfile
import threading
import time
from datetime import date, timedelta
from functools import partial
from html.parser import HTMLParser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

MODEL = "claude-opus-5-5"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()

SYSTEM_PROMPT = """You turn a batch of newsletter emails into a short morning \
briefing that will be read aloud by a smart speaker.

- Plain spoken English only: no markdown, bullet symbols, URLs, or emoji.
- Open with one sentence saying how many newsletters there are today.
- Group related stories across newsletters; lead with the most important.
- Name the source newsletter when it helps ("According to Morning Brew...").
- Skip ads, sponsor blurbs, referral programs, and unsubscribe text.
- Keep it under 400 words (about three minutes spoken)."""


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
        _, data = imap.search(None, "SINCE", since)
        for num in data[0].split():
            _, msg_data = imap.fetch(num, "(BODY.PEEK[])")
            msg = email.message_from_bytes(msg_data[0][1], policy=email.policy.default)
            if is_newsletter(msg, senders):
                out.append({"from": str(msg["From"]), "subject": str(msg["Subject"]),
                            "body": message_text(msg)})
    return out


# ---------- summarize ----------

def summarize(newsletters):
    import anthropic

    batch = "\n\n".join(
        f"<newsletter from=\"{n['from']}\" subject=\"{n['subject']}\">\n{n['body']}\n</newsletter>"
        for n in newsletters
    )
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


def text_to_mp3(text, path):
    from gtts import gTTS

    gTTS(text, lang="en").save(path)


def cast_mp3(path, device_name, port=8765):
    import pychromecast

    directory, filename = os.path.split(path)
    server = ThreadingHTTPServer(("", port), partial(SimpleHTTPRequestHandler, directory=directory))
    threading.Thread(target=server.serve_forever, daemon=True).start()

    casts, browser = pychromecast.get_listed_chromecasts(friendly_names=[device_name])
    try:
        if not casts:
            sys.exit(f"No Google Home named {device_name!r} found on this network.")
        cast = casts[0]
        cast.wait()
        mc = cast.media_controller
        mc.play_media(f"http://{lan_ip()}:{port}/{filename}", "audio/mpeg")
        mc.block_until_active()
        # ponytail: polling, switch to a status listener if this ever needs to be responsive
        time.sleep(3)
        while mc.status.player_state in ("PLAYING", "BUFFERING"):
            time.sleep(1)
    finally:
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
    args = ap.parse_args()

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
    print(summary)
    if args.dry_run:
        return

    with tempfile.TemporaryDirectory() as tmp:
        mp3 = args.save or os.path.join(tmp, "briefing.mp3")
        text_to_mp3(summary, mp3)
        cast_mp3(os.path.abspath(mp3), env("CAST_DEVICE"))


if __name__ == "__main__":
    main()
