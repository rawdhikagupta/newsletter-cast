<img src="assets/logo.png" alt="" width="96" align="left">

# newsletter-cast

[![test](https://github.com/rawdhikagupta/newsletter-cast/actions/workflows/test.yml/badge.svg)](https://github.com/rawdhikagupta/newsletter-cast/actions/workflows/test.yml)

Your newsletters, read aloud by your Google Home every morning.

`newsletter-cast` pulls the last day's newsletters from your inbox over IMAP, turns them into a three-minute spoken briefing with a free local LLM (or Claude), and plays it on a Google Home / Nest speaker on your network.

![newsletter-cast terminal output](assets/terminal.png)

```
Inbox (IMAP) ──► newsletters ──► Claude ──► briefing text ──► gTTS ──► mp3 ──► Google Home
```

## How it works

1. **Fetch.** Connects to your mailbox read-only (nothing is marked as read) and picks emails from the last `LOOKBACK_DAYS`. An email counts as a newsletter if it has a `List-Unsubscribe` header, or if its sender matches `NEWSLETTER_SENDERS` when you set that.
2. **Summarize.** Turns the batch into a briefing written for listening: no markdown or URLs, related stories grouped, ads skipped. It uses one of two backends:
   - **Local (default, free).** Any [Ollama](https://ollama.com) model, `llama3.2:3b` unless you set another. To fit a small model's context window it writes a short note on each newsletter, then writes the briefing from those notes.
   - **Claude.** Used automatically when `ANTHROPIC_API_KEY` is set. It sends the whole batch to `claude-opus-5-5` in a single call.
3. **Speak.** Converts the text to mp3 with gTTS, serves it from a tiny local HTTP server, and casts it to your speaker with `pychromecast`.

## Setup

Requires Python 3.11+, and the computer and the Google Home must be on the same Wi-Fi network.

```bash
git clone https://github.com/rawdhikagupta/newsletter-cast
cd newsletter-cast
pip install .

# For the free local backend:
brew install ollama && brew services start ollama
ollama pull llama3.2:3b
```

Set these environment variables:

| Variable | Required | Default | Notes |
|---|---|---|---|
| `ANTHROPIC_API_KEY` | no | | Set it to use Claude instead of a local model. Get one at console.anthropic.com |
| `OLLAMA_MODEL` | no | `llama3.2:3b` | Any pulled Ollama model, e.g. `qwen2.5:7b` if you have 16 GB+ RAM |
| `OLLAMA_HOST` | no | `http://localhost:11434` | |
| `IMAP_USER` | yes | | Your email address |
| `IMAP_PASSWORD` | yes | | An **app password**, not your normal password (see below) |
| `CAST_DEVICE` | yes | | The speaker's name in the Google Home app, e.g. `Living Room speaker` |
| `CAST_HOST` | no | | The speaker's IP address. Set it if the speaker isn't found automatically; the Google Home app shows it under device settings → Device information |
| `IMAP_HOST` | no | `imap.gmail.com` | iCloud: `imap.mail.me.com`, Outlook: `outlook.office365.com` |
| `IMAP_FOLDER` | no | `INBOX` | e.g. a Gmail label such as `Newsletters` |
| `NEWSLETTER_SENDERS` | no | | Comma-separated sender fragments, e.g. `morningbrew.com,substack.com` |
| `LOOKBACK_DAYS` | no | `1` | |
| `TTS_SPEED` | no | `1.0` | Speech speed, 0.5–2.0, e.g. `1.25`. Anything other than 1 needs ffmpeg (`brew install ffmpeg`) |

**App passwords:** Gmail: turn on 2-Step Verification, then create one at myaccount.google.com/apppasswords. iCloud: create one at appleid.apple.com under Sign-In and Security.

## Usage

```bash
newsletter-cast --dry-run           # print the briefing, don't play it
newsletter-cast                     # summarize and play on CAST_DEVICE
newsletter-cast --save today.mp3    # also keep the audio file
newsletter-cast --say "Hello"       # speaker test: skip email and summarizing
```

### Run it every morning

**macOS (launchd, recommended).** Unlike cron, launchd runs a missed job when the Mac wakes up. Save this as `~/Library/LaunchAgents/com.newsletter-cast.daily.plist`, replacing `/path/to/newsletter-cast` and the path to `newsletter-cast` (from `which newsletter-cast`):

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.newsletter-cast.daily</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/zsh</string><string>-c</string>
    <string>cd /path/to/newsletter-cast &amp;&amp; source .env &amp;&amp; /path/to/bin/newsletter-cast</string>
  </array>
  <key>StartCalendarInterval</key>
  <dict><key>Hour</key><integer>7</integer><key>Minute</key><integer>30</integer></dict>
  <key>StandardOutPath</key><string>/path/to/newsletter-cast/cast.log</string>
  <key>StandardErrorPath</key><string>/path/to/newsletter-cast/cast.log</string>
</dict>
</plist>
```

```bash
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.newsletter-cast.daily.plist   # enable
launchctl kickstart gui/$(id -u)/com.newsletter-cast.daily                                # run once now to test
launchctl bootout gui/$(id -u)/com.newsletter-cast.daily                                  # disable
```

If you use the local model, keep Ollama running at login: `brew services start ollama`.

**Linux (cron).** For 7:30 every day, add this with `crontab -e`:

```
30 7 * * * cd /path/to/newsletter-cast && . ./.env && newsletter-cast >> cast.log 2>&1
```

Here `.env` holds `export VAR=value` lines. Keep it out of git; it's already in `.gitignore`.

### Troubleshooting

- **"No Google Home named … found"**: set `CAST_HOST` to the speaker's IP. If `ping <speaker IP>` says *No route to host*, macOS is blocking the app you ran it from: allow it under System Settings → Privacy & Security → Local Network, then quit and reopen it.
- **The speaker is silent or stuck**: run `newsletter-cast --say "test"`. It skips email and summarizing, and its output shows the speaker's volume, its state, and whether it downloaded the audio.

## Use it from an AI agent

[skills/newsletter-cast/SKILL.md](skills/newsletter-cast/SKILL.md) is an agent skill. It teaches Claude Code (or any agent that supports SKILL.md) to install, configure, run, troubleshoot and schedule newsletter-cast. To install it for Claude Code:

```bash
mkdir -p ~/.claude/skills && cp -r skills/newsletter-cast ~/.claude/skills/
```

Then ask your agent something like *"read my newsletters out loud on my Google Home"*.

## Development

```bash
python test_newsletter_cast.py   # or: pytest
```

## License

MIT
