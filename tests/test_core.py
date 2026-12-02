import logging
from datetime import datetime
from zoneinfo import ZoneInfo
import pytest
from webwork_bot import auth
from webwork_bot.db import DB
from webwork_bot.redact import RedactFilter, register_secret, redact
from webwork_bot.scheduler import next_run
from webwork_bot.stop import is_stopped


def test_db_diff(cfg):
    db = DB(cfg.db_path)
    s = [{"url": "u1", "name": "A", "status": "open", "due_raw": "d", "due_iso": None},
         {"url": "u2", "name": "B", "status": "closed", "due_raw": None, "due_iso": None}]
    assert [a["url"] for a in db.sync_assignments(s)] == ["u1"]
    db.mark_announced("u1")
    assert db.sync_assignments(s) == []
    s.append({"url": "u3", "name": "C", "status": "open", "due_raw": None, "due_iso": None})
    assert [a["url"] for a in db.sync_assignments(s)] == ["u3"]


def test_backoff_and_block(cfg):
    t = [1000.0]
    b = auth.BackoffState(cfg, clock=lambda: t[0])
    b.check()
    b.failure()
    with pytest.raises(auth.LoginBackoff):
        b.check()
    t[0] += 61
    b.check()
    b.failure()
    t[0] += 500
    with pytest.raises(auth.LoginBlocked):
        b.failure()
    assert cfg.blocked_file.exists() and is_stopped(cfg)
    with pytest.raises(auth.LoginBlocked):
        b.check()


def test_stop_file(cfg):
    assert not is_stopped(cfg)
    cfg.stop_file.write_text("x")
    assert is_stopped(cfg)


def test_redaction():
    register_secret("hunter2pw")
    assert "hunter2pw" not in redact("pw is hunter2pw")
    assert "abc123" not in redact("cookie=abc123; x")
    rec = logging.LogRecord("n", 20, "", 0, "passwd=zzz sk-abcdefghijklmnop", (), None)
    RedactFilter().filter(rec)
    assert "zzz" not in rec.msg and "sk-abc" not in rec.msg


def test_next_run(cfg):
    tz = ZoneInfo(cfg.timezone)
    first = next_run(datetime(2026, 12, 1, 9, 0, tzinfo=tz), cfg)
    assert first.date().isoformat() == "2026-12-02" and first.hour == 5  # 05:00-05:59 window, no polling
    assert next_run(datetime(2026, 12, 1, 9, 0, tzinfo=tz), cfg) == first  # stable per day
    assert next_run(datetime(2026, 12, 2, 0, 5, tzinfo=tz), cfg).date().isoformat() == "2026-12-02"
