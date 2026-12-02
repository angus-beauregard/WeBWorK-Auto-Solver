from __future__ import annotations
import os
from dataclasses import dataclass
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Config:
    base_url: str
    timezone: str
    data_dir: Path
    logs_dir: Path
    nightly_time: str
    poll_hours: int
    heartbeat_time: str
    max_login_failures: int
    backoff_base: float
    caps: dict
    models: dict
    window_minutes: int = 0
    pacing_min: int = 0
    pacing_max: int = 0

    @property
    def fast_file(self) -> Path:
        return self.data_dir / "FAST"

    @property
    def stop_file(self) -> Path:
        return self.data_dir / "STOP"

    @property
    def blocked_file(self) -> Path:
        return self.data_dir / "LOGIN_BLOCKED"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "state.db"

    @property
    def session_file(self) -> Path:
        return self.data_dir / "session.json"

    @property
    def login_state_file(self) -> Path:
        return self.data_dir / "login_state.json"


def load_config(path: str | Path | None = None, **overrides) -> Config:
    p = Path(path) if path else ROOT / "config.yaml"
    d = yaml.safe_load(p.read_text())
    data_dir = Path(overrides.get("data_dir", os.environ.get("BOT_DATA_DIR", d.get("data_dir", "data"))))
    logs_dir = Path(overrides.get("logs_dir", os.environ.get("BOT_LOGS_DIR", d.get("logs_dir", "logs"))))
    cfg = Config(
        base_url=overrides.get("base_url", d["base_url"]).rstrip("/"),
        timezone=d["timezone"], data_dir=data_dir, logs_dir=logs_dir,
        nightly_time=d["schedule"]["nightly_time"], poll_hours=int(d["schedule"]["poll_hours"]),
        heartbeat_time=d["schedule"]["heartbeat_time"],
        max_login_failures=int(d["login"]["max_failures"]),
        backoff_base=float(d["login"]["backoff_base_seconds"]),
        caps=d["caps"], models=d["models"],
        window_minutes=int(d["schedule"].get("window_minutes", 0)),
        pacing_min=int(d.get("pacing", {}).get("min_seconds", 0)),
        pacing_max=int(d.get("pacing", {}).get("max_seconds", 0)),
    )
    cfg.data_dir.mkdir(parents=True, exist_ok=True)
    cfg.logs_dir.mkdir(parents=True, exist_ok=True)
    return cfg
