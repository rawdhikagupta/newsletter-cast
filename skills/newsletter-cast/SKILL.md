---
name: newsletter-cast
description: Summarize the user's email newsletters into a short spoken briefing and play it on a Google Home / Nest speaker, or make the speaker say any text. Use when the user wants their newsletters read aloud, a daily audio briefing, to test or troubleshoot their Google Home from the computer, or to schedule a morning briefing.
---

# newsletter-cast

`newsletter-cast` reads recent newsletters from the user's inbox over IMAP (read-only), summarizes them into a spoken briefing (about 3 minutes) with a local Ollama model, or with Claude if `ANTHROPIC_API_KEY` is set, and casts the audio to a Google Home speaker on the same Wi-Fi network.

Source and full docs: https://github.com/rawdhikagupta/newsletter-cast

## Requirements

- Python 3.11+, and a computer on the **same Wi-Fi network** as the speaker.
- For the free local backend: [Ollama](https://ollama.com) running, with a model pulled (default `llama3.2:3b`, about 2 GB).

## Install

```bash
git clone https://github.com/rawdhikagupta/newsletter-cast
cd newsletter-cast
pip install .
# Free local summarizer (skip if the user has an Anthropic API key):
brew install ollama && brew services start ollama && ollama pull llama3.2:3b   # macOS
```

Ask before installing Ollama: it runs a background service and downloads about 2 GB.

## Configure

Settings are environment variables kept in a `.env` file in the repo (gitignored). Create it from the template with `cp .env.example .env`, then have **the user** fill it in.

**Never ask the user to paste passwords or API keys into the chat.** Tell them which lines to edit in `.env` and wait for them to say it's done.

| Variable | Notes |
|---|---|
| `IMAP_USER`, `IMAP_PASSWORD` | Email address and an **app password**, not their normal password. Gmail: turn on 2-Step Verification, then create one at myaccount.google.com/apppasswords. iCloud: appleid.apple.com → Sign-In and Security |
| `IMAP_HOST` | Default `imap.gmail.com`; iCloud `imap.mail.me.com`; Outlook `outlook.office365.com` |
| `CAST_DEVICE` | The speaker's name in the Google Home app. Apostrophe style and case don't matter |
| `CAST_HOST` | Optional: the speaker's IP address, for when it isn't found automatically |
| `NEWSLETTER_SENDERS` | **Strongly recommended.** Comma-separated sender fragments, e.g. `substack.com,news@daily.therundown.ai`. Without it, every email with an unsubscribe header counts, which includes promotions; that is slow and produces poor briefings |
| `LOOKBACK_DAYS` | Default `1` |
| `TTS_SPEED` | Speech speed 0.5–2.0 (default `1.0`; `1.25` suits most listeners). Values other than 1 need ffmpeg |
| `OLLAMA_MODEL` | Default `llama3.2:3b`; `qwen2.5:7b` gives better briefings on machines with 16 GB+ RAM |
| `ANTHROPIC_API_KEY` | Optional; when set, Claude is used instead of Ollama |

To suggest `NEWSLETTER_SENDERS`, you can list the senders with `List-Unsubscribe` headers from the last day and ask the user which ones are real newsletters.

## Run

Always `source .env` first, from the repo directory.

```bash
newsletter-cast --dry-run                 # fetch + summarize, print only (no speaker needed)
newsletter-cast --say "Hello from your computer"   # speaker test: skip email and summarizing
newsletter-cast                           # full run: summarize and play on the speaker
newsletter-cast --save today.mp3          # also keep the audio
```

Suggested order for a first setup: `--dry-run` (checks email and the summarizer), then `--say` (checks the speaker), then the full run.

The local model takes about 30–60 s per newsletter on a laptop. Use a long command timeout, or run it in the background.

## Troubleshooting

Read the program's output: each speaker step prints its progress and explains failures.

- **"No Google Home named … found (found: none)"** or **`No route to host`**: on macOS this is usually the **Local Network privacy setting**, not the network. Agents' shell commands are often blocked even when the user's own Terminal isn't. Check:
  1. `ping -c 2 <speaker IP>` from the agent's shell. *No route to host* means macOS is blocking this app.
  2. Fix: System Settings → Privacy & Security → Local Network → enable the app the agent runs in (e.g. Visual Studio Code, Terminal), then quit and reopen it. Sometimes a reboot is needed.
  3. If the agent still can't reach the speaker, give the user the exact command to run in their own Terminal.

  To find the speaker's name and IP without local network permission: `dns-sd -B _googlecast._tcp local.` (macOS's own discovery service), or the Google Home app → device settings → Device information.
- **"Found the speaker but couldn't connect"**: set `CAST_HOST` to the speaker's IP. Routers can change it, so suggest reserving the IP in the router.
- **Silent playback**: the output shows `Speaker volume`. If it's 0% or muted, ask the user to say "Hey Google, volume 6".
- **Stuck buffering / "never started playing"**: a leftover session on the speaker. The program closes those automatically; if it persists, the user can say "Hey Google, stop" or unplug the speaker for 10 seconds.
- **`downloaded the audio …: NO`**: the speaker can't reach the computer's audio server (port 8765). Check the firewall, and that nothing else is using the port.
- **IMAP login fails**: almost always a normal password used instead of an app password, or 2-Step Verification is off.
- **Can't reach Ollama**: run `ollama serve`, or `brew services start ollama`.

## Daily schedule

**macOS:** use a launchd agent rather than cron, since launchd runs a missed job when the Mac wakes. The README has a ready-made plist. Fill in the absolute repo path and the path from `which newsletter-cast`, save it to `~/Library/LaunchAgents/com.newsletter-cast.daily.plist`, then:

```bash
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.newsletter-cast.daily.plist
launchctl kickstart gui/$(id -u)/com.newsletter-cast.daily    # test now; output goes to cast.log
```

Ask before running `kickstart`: it plays audio on the speaker. Afterwards, read `cast.log` to confirm `Done.`

**Linux:** use cron, e.g. `0 9 * * * cd /path/to/newsletter-cast && . ./.env && newsletter-cast >> cast.log 2>&1`.

Check when the user's newsletters arrive. A briefing scheduled before a newsletter lands will read the previous day's issue.
