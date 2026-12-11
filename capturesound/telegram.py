"""Minimal Telegram Bot API client (only what the pipeline needs)."""

from __future__ import annotations

from pathlib import Path

import requests

API = "https://api.telegram.org/bot{token}/{method}"


class Telegram:
    def __init__(self, token: str):
        self.token = token
        self.session = requests.Session()

    def _call(self, method: str, files=None, http_timeout: int = 60, **params):
        resp = self.session.post(
            API.format(token=self.token, method=method),
            data=params if files else None,
            json=None if files else params,
            files=files,
            timeout=http_timeout,
        )
        payload = resp.json()
        if not payload.get("ok"):
            raise RuntimeError(f"Telegram {method} failed: {payload.get('description')}")
        return payload["result"]

    def get_updates(self, offset: int | None = None) -> list[dict]:
        """Return pending updates. Telegram keeps them for 24 hours."""
        params = {"timeout": 0, "allowed_updates": ["message"]}
        if offset is not None:
            params["offset"] = offset
        return self._call("getUpdates", **params)

    def acknowledge(self, last_update_id: int) -> None:
        """Mark every update up to last_update_id as handled, server side.

        Telegram forgets updates older than the offset you pass, so no state
        has to be stored in the repository between runs.
        """
        self._call("getUpdates", offset=last_update_id + 1, limit=1, timeout=0)

    def send_message(self, chat_id: int | str, text: str, reply_to: int | None = None) -> None:
        params = {"chat_id": chat_id, "text": text, "disable_web_page_preview": True}
        if reply_to:
            params["reply_parameters"] = {"message_id": reply_to, "allow_sending_without_reply": True}
        self._call("sendMessage", **params)

    def send_audio(self, chat_id: int | str, path: Path, title: str, performer: str,
                   cover: Path | None = None) -> None:
        files = {"audio": (path.name, path.open("rb"), "audio/mpeg")}
        if cover and cover.exists():
            files["thumbnail"] = (cover.name, cover.open("rb"), "image/jpeg")
        try:
            self._call("sendAudio", files=files, http_timeout=300, chat_id=str(chat_id),
                       title=title, performer=performer)
        finally:
            for _, fh, _ in files.values():
                fh.close()
