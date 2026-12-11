"""Download YouTube audio as tagged MP3s with yt-dlp."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import yt_dlp
from yt_dlp.postprocessor import PostProcessor
from yt_dlp.utils import sanitize_filename

YOUTUBE_URL_RE = re.compile(
    r"https?://(?:www\.|m\.|music\.)?(?:youtube\.com|youtu\.be)/[^\s<>\"']+",
    re.IGNORECASE,
)

# Noise commonly appended to music video titles.
TITLE_NOISE_RE = re.compile(
    r"\s*[\(\[](?:official\s*(?:music\s*)?(?:video|audio|lyric(?:s)?\s*video|visualizer)|"
    r"lyrics?|audio|hd|hq|4k|clip\s*officiel|visualizer)[\)\]]",
    re.IGNORECASE,
)


def find_youtube_urls(text: str) -> list[str]:
    return [m.group(0).rstrip(".,);") for m in YOUTUBE_URL_RE.finditer(text or "")]


def is_playlist_url(url: str) -> bool:
    """A /playlist?list=... link is a playlist. A watch?v=...&list=... link is
    treated as the single video, since that is what was being watched."""
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    return "list" in query and "v" not in query and not parsed.netloc.endswith("youtu.be")


@dataclass
class Track:
    path: Path
    title: str
    artist: str
    folder: str


@dataclass
class Result:
    tracks: list[Track] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    playlist_title: str | None = None


def _clean_artist(name: str) -> str:
    name = re.sub(r"\s*-\s*Topic$", "", name or "").strip()
    name = re.sub(r"VEVO$", "", name).strip()
    return name


class TagPP(PostProcessor):
    """Runs before download: works out artist / title / album / track number
    so FFmpegMetadata writes good ID3 tags and the file gets a clean name."""

    def run(self, info):
        artist = info.get("artist") or ", ".join(info.get("artists") or []) or None
        title = info.get("track") or None
        raw_title = TITLE_NOISE_RE.sub("", info.get("title") or "").strip()

        if not (artist and title):
            if " - " in raw_title:
                left, right = raw_title.split(" - ", 1)
                artist, title = artist or left.strip(), title or right.strip()
            else:
                artist = artist or _clean_artist(info.get("uploader") or info.get("channel") or "")
                title = title or raw_title

        playlist = info.get("playlist_title") if info.get("playlist_id") else None
        album = info.get("album") or playlist

        info["artist"] = artist or "Unknown artist"
        info["track"] = title or "Unknown title"
        if album:
            info["album"] = album
        if playlist and info.get("playlist_index"):
            info["track_number"] = info["playlist_index"]
        info["cs_folder"] = sanitize_filename(playlist or "Singles", restricted=False)
        info["cs_name"] = sanitize_filename(f"{info['artist']} - {info['track']}", restricted=False)
        return [], info


class SquareCoverPP(PostProcessor):
    """Crop the 16:9 YouTube thumbnail to a centered square, album-style."""

    def run(self, info):
        for thumb in info.get("thumbnails") or []:
            src = thumb.get("filepath")
            if not src or not Path(src).exists():
                continue
            tmp = Path(src).with_name("square_" + Path(src).name)
            proc = subprocess.run(
                ["ffmpeg", "-y", "-loglevel", "error", "-i", src,
                 "-vf", "crop='min(iw,ih)':'min(iw,ih)'", "-q:v", "2", str(tmp)],
                capture_output=True,
            )
            if proc.returncode == 0:
                tmp.replace(src)
            else:
                self.report_warning(f"Could not crop cover: {proc.stderr.decode()[-200:]}")
        return [], info


class CollectPP(PostProcessor):
    def __init__(self, sink: list[Track]):
        super().__init__()
        self.sink = sink

    def run(self, info):
        self.sink.append(Track(
            path=Path(info["filepath"]),
            title=info.get("track") or info.get("title") or "",
            artist=info.get("artist") or "",
            folder=info.get("cs_folder") or "Singles",
        ))
        return [], info


class _Logger:
    """Keep yt-dlp's per-item errors so they can be reported back on Telegram."""

    def __init__(self, errors: list[str]):
        self.errors = errors

    def debug(self, msg):
        if not msg.startswith("[debug]"):
            print(msg)

    def info(self, msg):
        print(msg)

    def warning(self, msg):
        print(f"WARNING: {msg}")

    def error(self, msg):
        print(msg)
        self.errors.append(re.sub(r"^ERROR:\s*", "", msg))


def download_audio(url: str, out_dir: Path, cookiefile: str | None = None,
                   max_items: int = 200) -> Result:
    result = Result()
    playlist = is_playlist_url(url)
    opts = {
        "format": "bestaudio/best",
        "outtmpl": str(out_dir / "%(cs_folder)s" / "%(cs_name)s.%(ext)s"),
        "noplaylist": not playlist,
        "playlistend": max_items,
        "ignoreerrors": True,  # one broken video must not sink a playlist
        "writethumbnail": True,
        "overwrites": True,
        "quiet": False,
        "noprogress": True,
        "logger": _Logger(result.errors),
        "postprocessors": [
            {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "0"},
            {"key": "FFmpegThumbnailsConvertor", "format": "jpg", "when": "before_dl"},
            {"key": "FFmpegMetadata", "add_metadata": True, "add_chapters": False},
            {"key": "EmbedThumbnail"},
        ],
    }
    if cookiefile:
        opts["cookiefile"] = cookiefile

    with yt_dlp.YoutubeDL(opts) as ydl:
        ydl.add_post_processor(TagPP(), when="pre_process")
        ydl.add_post_processor(SquareCoverPP(), when="before_dl")
        ydl.add_post_processor(CollectPP(result.tracks), when="after_move")
        try:
            info = ydl.extract_info(url, download=True)
        except yt_dlp.utils.DownloadError as exc:
            if not result.errors:
                result.errors.append(str(exc))
            return result
        if info and info.get("_type") == "playlist":
            result.playlist_title = info.get("title")
    return result
