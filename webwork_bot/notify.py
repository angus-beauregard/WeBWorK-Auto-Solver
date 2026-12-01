from __future__ import annotations
from datetime import datetime
from pathlib import Path
from typing import Protocol
from .redact import redact


class Notifier(Protocol):
    def send(self, kind: str, message: str) -> None: ...


class ConsoleFileNotifier:
    """M1 backend; Telegram backend arrives in M2 behind the same interface."""
    def __init__(self, logs_dir):
        self.path = Path(logs_dir) / "notifications.log"
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def send(self, kind: str, message: str) -> None:
        line = f"{datetime.now().isoformat(timespec='seconds')} [{kind}] {redact(message)}"
        print(line)
        with open(self.path, "a") as f:
            f.write(line + "\n")
