# newsletter-cast

[![test](https://github.com/rawdhikagupta/newsletter-cast/actions/workflows/test.yml/badge.svg)](https://github.com/rawdhikagupta/newsletter-cast/actions/workflows/test.yml)

Your newsletters, read aloud by your Google Home every morning.

`newsletter-cast` pulls the last day's newsletters from your inbox over IMAP, has Claude turn them into a three-minute spoken briefing, and plays it on a Google Home / Nest speaker on your network.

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

**App passwords:** Gmail: turn on 2-Step Verification, then create one at myaccount.google.com/apppasswords. iCloud: create one at appleid.apple.com under Sign-In and Security.

## Usage

```bash
newsletter-cast --dry-run           # print the briefing, don't play it
newsletter-cast                     # summarize and play on CAST_DEVICE
newsletter-cast --save today.mp3    # also keep the audio file
newsletter-cast --say "Hello"       # speaker test: skip email and summarizing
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
