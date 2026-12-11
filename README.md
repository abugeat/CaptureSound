# CaptureSound

Send a YouTube link to your Telegram bot, get the MP3 back in the chat a few
minutes later, tagged (title, artist, album, track number) with a square cover.
Then save it to VLC on your iPhone.

How it works: a GitHub Actions workflow runs every 15 minutes, reads new
messages sent to the bot, downloads the audio with
[yt-dlp](https://github.com/yt-dlp/yt-dlp), converts it to MP3, tags it, and
sends it back to you with the bot. Nothing is stored in this repository:
Telegram itself remembers which messages were already handled.

- A video link gives one MP3.
- A playlist link (`youtube.com/playlist?list=...`) gives one MP3 per video
  (up to 200), with the playlist name as album and its position as track number.
- A `watch?v=...&list=...` link is treated as the single video.
- Tracks over Telegram's 50 MB bot limit (about an hour at full quality) are
  re-encoded at a lower bitrate so they still fit.

## Setup

### 1. Create the bot
1. In Telegram, open a chat with **@BotFather** and send `/newbot`.
2. Pick a display name (e.g. `CaptureSound`) and a username ending in `bot`
   (e.g. `CaptureSoundBot`, or a variant if it is taken).
3. BotFather replies with a token like `123456:ABC-DEF...`. Keep it secret.

### 2. Add the token to GitHub
In this repo: **Settings › Secrets and variables › Actions › New repository secret**

| Name | Value |
| --- | --- |
| `TELEGRAM_BOT_TOKEN` | the token from BotFather |

### 3. Find your chat id
1. Send any message to your bot (e.g. `hi`).
2. In **Actions › Capture sound**, click **Run workflow**.
3. The bot answers with `Your chat id is 123456789`.
4. Add a second secret `ALLOWED_CHAT_IDS` with that number. Only chats listed
   there (comma separated) are served; anyone else is ignored.

### 4. Use it
Send a YouTube link to the bot. Within about 15 minutes (GitHub sometimes
delays scheduled runs) the MP3 arrives in the chat. To get it into VLC on
iPhone: tap the track's menu › **Share** (or **Save to Files**) and pick
**VLC**, or save it to **On My iPhone › VLC**. It then shows in VLC's library
and plays offline.

You can also start a run right away with **Actions › Capture sound › Run workflow**.

## If YouTube blocks the download

YouTube sometimes refuses downloads from GitHub's servers with
"Sign in to confirm you're not a bot". The bot tells you when that happens.
Options, from easiest:

1. **Resend later.** It is often temporary and depends on which server runs the job.
2. **Add YouTube cookies.** Use a throwaway Google account (YouTube can flag
   accounts used this way). In a private browser window, sign in to YouTube,
   export cookies in Netscape format (e.g. with the "Get cookies.txt LOCALLY"
   extension), close the window, and paste the file content into a secret
   named `YT_COOKIES`. Cookies expire after a few weeks.
3. **Run it from home.** Register a computer on your home network as a
   [self-hosted runner](https://docs.github.com/en/actions/hosting-your-own-runners)
   and change `runs-on: ubuntu-latest` to `runs-on: self-hosted` in
   `.github/workflows/capture.yml`. Home connections are rarely blocked.

## Good to know
- Telegram keeps unread bot messages for 24 hours, so the workflow must keep
  running at least once a day.
- GitHub turns off scheduled workflows in public repos after 60 days without
  any commit. It emails you first; re-enable it from the Actions tab.
- Idle runs (no new messages) stop after a few seconds.

## Run locally
Needs Python 3.10+, ffmpeg and [Deno](https://deno.com) (yt-dlp uses it for YouTube).

```sh
pip install -r requirements.txt
TELEGRAM_BOT_TOKEN=... ALLOWED_CHAT_IDS=... python -m capturesound.main
python -m pytest tests   # unit tests
```
