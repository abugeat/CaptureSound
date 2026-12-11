"""One polling pass: read new Telegram messages, turn YouTube links into
tagged MP3s, send them back to the chat, then acknowledge the messages."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from .downloader import Track, download_audio, find_youtube_urls
from .telegram import Telegram

# Bots may upload files up to 50 MB. Keep a little headroom.
TELEGRAM_MAX_BYTES = 49 * 1024 * 1024


def _duration_seconds(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return float(out or 0)


def fit_for_telegram(track: Track) -> Path | None:
    """Return a file under the upload limit, re-encoding long tracks at a lower
    bitrate if needed. None when even 48 kbps would be too big."""
    size = track.path.stat().st_size
    if size <= TELEGRAM_MAX_BYTES:
        return track.path
    duration = _duration_seconds(track.path)
    kbps = int(TELEGRAM_MAX_BYTES * 8 / max(duration, 1) / 1000 * 0.92)
    kbps = min(kbps, 192)
    if kbps < 48:
        return None
    smaller = track.path.with_suffix(".small.mp3")
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(track.path),
         "-map", "0", "-c:v", "copy", "-c:a", "libmp3lame", "-b:a", f"{kbps}k",
         "-id3v2_version", "3", str(smaller)],
        check=True,
    )
    return smaller


def handle_message(tg: Telegram, message: dict, cookiefile: str | None, work: Path) -> None:
    chat_id = message["chat"]["id"]
    msg_id = message["message_id"]
    urls = find_youtube_urls(message.get("text") or message.get("caption") or "")
    if not urls:
        tg.send_message(chat_id, "No YouTube link found in that message.", reply_to=msg_id)
        return

    for url in urls:
        result = download_audio(url, work / str(msg_id), cookiefile=cookiefile)
        sent = 0
        for track in result.tracks:
            path = fit_for_telegram(track)
            if path is None:
                result.errors.append(f"{track.artist} - {track.title}: too long to send on Telegram")
                continue
            try:
                tg.send_audio(chat_id, path, title=track.title, performer=track.artist)
                sent += 1
            except Exception as exc:  # keep going with the rest of a playlist
                result.errors.append(f"{track.artist} - {track.title}: {exc}")

        if result.playlist_title or result.errors or not sent:
            lines = []
            if result.playlist_title:
                lines.append(f"Playlist \"{result.playlist_title}\": {sent} track(s) sent.")
            elif not sent:
                lines.append("Couldn't get audio from that link.")
            if result.errors:
                lines.append("Problems:")
                lines += [f"• {e[:300]}" for e in result.errors[:10]]
                if any("not a bot" in e or "Sign in" in e for e in result.errors):
                    lines.append("YouTube blocked the download server. Resend the link later, "
                                 "or set the YT_COOKIES secret (see README).")
            tg.send_message(chat_id, "\n".join(lines), reply_to=msg_id)


def main() -> int:
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        print("TELEGRAM_BOT_TOKEN is not set", file=sys.stderr)
        return 1
    allowed = {c.strip() for c in os.environ.get("ALLOWED_CHAT_IDS", "").split(",") if c.strip()}

    cookiefile = None
    cookies = os.environ.get("YT_COOKIES", "").strip()
    if cookies:
        fd, cookiefile = tempfile.mkstemp(suffix=".txt")
        with os.fdopen(fd, "w") as fh:
            fh.write(cookies + "\n")

    tg = Telegram(token)
    updates = tg.get_updates()
    print(f"{len(updates)} new update(s)")
    if not updates:
        return 0

    failed = False
    with tempfile.TemporaryDirectory() as tmp:
        for update in updates:
            message = update.get("message")
            if not message:
                continue
            chat_id = str(message["chat"]["id"])
            if chat_id not in allowed:
                # The bot is public: answer strangers with their chat id only,
                # so the owner can find theirs during setup.
                print(f"Ignoring message from chat {chat_id}")
                if not allowed:
                    tg.send_message(chat_id, f"Your chat id is {chat_id}. Add it to the "
                                             "ALLOWED_CHAT_IDS secret to use this bot.")
                continue
            try:
                handle_message(tg, message, cookiefile, Path(tmp))
            except Exception as exc:
                failed = True
                print(f"Update {update['update_id']} failed: {exc!r}", file=sys.stderr)
                try:
                    tg.send_message(chat_id, f"Something went wrong: {exc}", reply_to=message["message_id"])
                except Exception:
                    pass

    # Acknowledge last, so a crash mid-run means the messages are retried.
    tg.acknowledge(updates[-1]["update_id"])
    if cookiefile:
        os.unlink(cookiefile)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
