"""Telegram notifier + command poller. Single chat-ID allowlist; all other senders ignored.
Works without a token (factory falls back to Console/File)."""
from __future__ import annotations
import logging
from pathlib import Path
from .net import post_json
from .notify import ConsoleFileNotifier
from .redact import redact, register_secret

log = logging.getLogger(__name__)


class TelegramNotifier:
    def __init__(self, token: str, chat_id: int, cfg, fallback: ConsoleFileNotifier, post=post_json):
        register_secret(token)
        self.token, self.chat_id, self.cfg, self.fb, self.post = token, int(chat_id), cfg, fallback, post
        self.offset = 0

    def _api(self, method: str, payload: dict) -> dict:
        return self.post(f"https://api.telegram.org/bot{self.token}/{method}", payload)

    def send(self, kind: str, message: str) -> bool:
        self.fb.send(kind, message)  # always keep a local log
        try:
            message = redact(f"[{kind}] {message}")
            for start in range(0, len(message), 1900):
                response = self._api("sendMessage", {"chat_id": self.chat_id, "text": message[start:start + 1900]})
                if response.get("ok") is False:
                    return False
            return True
        except Exception as e:  # never leak token via exception text
            log.warning("telegram send failed: %s", redact(str(e)))
            return False

    def poll_commands(self, db=None, timeout: int = 0) -> list[str]:
        """Handle /stop, /resume, /status, /scan, /fast from the allowlisted chat only. Returns handled commands."""
        handled = []
        if db is not None:
            self.offset = int(db.get_meta("telegram_offset", self.offset))
        try:
            r = self._api("getUpdates", {"offset": self.offset, "timeout": int(timeout)})
        except Exception as e:
            log.warning("telegram poll failed: %s", redact(str(e)))
            return handled
        for u in r.get("result", []):
            self.offset = u["update_id"] + 1
            if db is not None:
                db.set_meta("telegram_offset", self.offset)
            m = u.get("message") or {}
            chat = m.get("chat") or {}
            if chat.get("id") != self.chat_id or chat.get("type", "private") != "private":
                continue  # allowlist
            parts = (m.get("text") or "").strip().split(maxsplit=1)
            cmd = parts[0].split("@")[0].lower() if parts else ""
            if cmd == "/stop":
                self.cfg.stop_file.write_text("stopped via telegram\n")
                self.send("stopped", "STOP file written; all activity halted")
            elif cmd == "/resume":
                self.cfg.stop_file.unlink(missing_ok=True)
                self.send("resumed", "STOP file removed")
            elif cmd == "/status":
                from .stop import is_stopped
                self.send("status", "paused" if is_stopped(self.cfg) else "running")
            elif cmd == "/fast":
                self.cfg.fast_file.write_text("fast\n")  # picked up by a waiting or starting run
            elif cmd == "/scan":
                pass  # the daemon starts the run and acknowledges it
            else:
                continue
            handled.append(cmd)
        return handled


def _secret(name: str) -> str | None:
    for base in (Path("/run/secrets"), Path("secrets")):
        p = base / name
        if p.is_file():
            v = p.read_text().strip()
            if v:
                return v
    return None


def make_notifier(cfg, post=post_json):
    fb = ConsoleFileNotifier(cfg.logs_dir)
    token, chat = _secret("telegram_token"), _secret("telegram_chat_id")
    if token and chat:
        return TelegramNotifier(token, int(chat), cfg, fb, post)
    return fb
