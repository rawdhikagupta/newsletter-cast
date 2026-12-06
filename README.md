# newsletter-cast

[![test](https://github.com/rawdhikagupta/newsletter-cast/actions/workflows/test.yml/badge.svg)](https://github.com/rawdhikagupta/newsletter-cast/actions/workflows/test.yml)

Your newsletters, read aloud by your Google Home every morning.

`newsletter-cast` pulls the last day's newsletters from your inbox over IMAP, has Claude turn them into a three-minute spoken briefing, and plays it on a Google Home / Nest speaker on your network.

```
Inbox (IMAP) ──► newsletters ──► Claude ──► briefing text ──► gTTS ──► mp3 ──► Google Home
```

## How it works

1. **Fetch.** Connects to your mailbox read-only (nothing is marked as read) and picks emails from the last `LOOKBACK_DAYS`. An email counts as a newsletter if it has a `List-Unsubscribe` header, or if its sender matches `NEWSLETTER_SENDERS` when you set that.
2. **Summarize.** Sends the batch to Claude (`claude-opus-5-5`) with a prompt tuned for listening: no markdown or URLs, related stories grouped, ads skipped.
3. **Speak.** Converts the text to mp3 with gTTS, serves it from a tiny local HTTP server, and casts it to your speaker with `pychromecast`.

## Setup

Requires Python 3.10+, and the computer and the Google Home must be on the same Wi-Fi network.

```bash
git clone https://github.com/rawdhikagupta/newsletter-cast
cd newsletter-cast
pip install .
```

Set these environment variables:

| Variable | Required | Default | Notes |
|---|---|---|---|
| `ANTHROPIC_API_KEY` | yes | | From console.anthropic.com |
| `IMAP_USER` | yes | | Your email address |
| `IMAP_PASSWORD` | yes | | An **app password**, not your normal password (see below) |
| `CAST_DEVICE` | yes | | The speaker's name in the Google Home app, e.g. `Living Room speaker` |
| `IMAP_HOST` | no | `imap.gmail.com` | iCloud: `imap.mail.me.com`, Outlook: `outlook.office365.com` |
| `IMAP_FOLDER` | no | `INBOX` | e.g. a Gmail label such as `Newsletters` |
| `NEWSLETTER_SENDERS` | no | | Comma-separated sender fragments, e.g. `morningbrew.com,substack.com` |
| `LOOKBACK_DAYS` | no | `1` | |

**App passwords:** Gmail: turn on 2-Step Verification, then create one at myaccount.google.com/apppasswords. iCloud: create one at appleid.apple.com under Sign-In and Security.

## Usage

```bash
newsletter-cast --dry-run           # print the briefing, don't play it
newsletter-cast                     # summarize and play on CAST_DEVICE
newsletter-cast --save today.mp3    # also keep the audio file
```

### Run it every morning

macOS/Linux cron, 7:30 every day (`crontab -e`):

```
30 7 * * * cd /path/to/newsletter-cast && . ./.env && newsletter-cast >> cast.log 2>&1
```

Here `.env` holds `export VAR=value` lines. Keep it out of git; it's already in `.gitignore`.

## Development

```bash
python test_newsletter_cast.py   # or: pytest
```

## License

MIT
