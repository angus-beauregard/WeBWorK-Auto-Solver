from __future__ import annotations
import logging
from logging.handlers import RotatingFileHandler
import re

_secrets: set[str] = set()
_PATTERNS = [
    re.compile(r"(?i)(passwd|password|api[_-]?key|token|cookie|set-cookie|authorization)(\s*[=:]\s*)[^\s,;&\"']+"),
    re.compile(r"sk-[A-Za-z0-9_\-]{10,}"),
]


def register_secret(value: str | None) -> None:
    if value and len(value) >= 3:
        _secrets.add(value)


def redact(text: str) -> str:
    for s in _secrets:
        text = text.replace(s, "***")
    text = _PATTERNS[0].sub(lambda m: f"{m.group(1)}{m.group(2)}***", text)
    return _PATTERNS[1].sub("***", text)


class RedactFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact(record.getMessage())
        record.args = ()
        return True


def setup_logging(logs_dir, level=logging.INFO) -> None:
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    root = logging.getLogger()
    root.setLevel(level)
    for h in (logging.StreamHandler(), RotatingFileHandler(f"{logs_dir}/bot.log", maxBytes=500_000, backupCount=1)):
        h.setFormatter(fmt)
        h.addFilter(RedactFilter())
        root.addHandler(h)
