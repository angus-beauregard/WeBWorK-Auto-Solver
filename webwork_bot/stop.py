from __future__ import annotations
from .config import Config


def is_stopped(cfg: Config) -> bool:
    return cfg.stop_file.exists() or cfg.blocked_file.exists()
