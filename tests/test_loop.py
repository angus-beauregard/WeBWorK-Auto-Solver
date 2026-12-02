import json
import pytest
from playwright.sync_api import sync_playwright
from webwork_bot import auth
from webwork_bot.assignment import solve_assignment
from webwork_bot.db import DB
from webwork_bot.llm import AnthropicSolver, cost
from webwork_bot.navigation import Navigator
from webwork_bot.notify import ConsoleFileNotifier
from webwork_bot.sim.site import FakeSite, SIM_BASE, SIM_USER, SIM_PASS
from webwork_bot.config import load_config
from webwork_bot.telegram import TelegramNotifier


class Scripted:
    """Fake solver: answer list per angle for the unlimited-attempt problem 1."""
    def __init__(self, seq, conf=0.9): self.seq, self.conf, self.calls = seq, conf, 0
    def solve(self, q, angle=0, feedback=""):
        if not q["url"].endswith("/1/"):
            return None
        self.calls += 1
        a = self.seq[min(angle, len(self.seq) - 1)]
        return {"answers": {"AnSwEr0001": a}, "confidence": self.conf, "usd": 0.01, "tokens": 100, "model": "fake"}


def run(tmp_path, solver, allow, monkeypatch):
    if allow:
        monkeypatch.setenv("WEBWORK_ALLOW_SUBMIT", "1")
    else:
        monkeypatch.delenv("WEBWORK_ALLOW_SUBMIT", raising=False)
    cfg = load_config(data_dir=tmp_path / "d", logs_dir=tmp_path / "l", base_url=SIM_BASE)
    site = FakeSite(allow_submit=allow)
    with sync_playwright() as pw:
        sess = auth.WebworkSession(cfg, pw, creds=(SIM_USER, SIM_PASS), route_handler=site.handle)
        nav, db, n = Navigator(sess), DB(cfg.db_path), ConsoleFileNotifier(cfg.logs_dir)
        a = {"name": "Derivatives 1", "url": f"{SIM_BASE}/Derivatives_1/"}
        out = solve_assignment(cfg, nav, db, solver, n, a)
        sess.close()
    return out, site, db, (cfg.logs_dir / "notifications.log").read_text()


def test_dry_run_never_submits(tmp_path, monkeypatch):
    out, site, db, log = run(tmp_path, Scripted(["12"]), False, monkeypatch)
    assert site.submits == 0 and site.violations == [] and "dry_run" in log


def test_escalation_then_success(tmp_path, monkeypatch):
    s = Scripted(["99", "12"])
    out, site, db, log = run(tmp_path, s, True, monkeypatch)
    assert site.submits == 2 and s.calls == 2 and out["done"] == 1
    assert db.month_spend() > 0


def test_bounded_failure_and_low_attempt_guard(tmp_path, monkeypatch):
    s = Scripted(["1", "2", "3"])
    out, site, db, log = run(tmp_path, s, True, monkeypatch)
    assert site.submits == 3 and "help_needed" in log  # 3 angles then stop
    # problem 3 has 2 attempts left: low-confidence never submits
    s2 = Scripted(["1"], conf=0.1)
    out, site, db, log = run(tmp_path, s2, True, monkeypatch)
    assert site.submits == 3  # (new site) only the unlimited problem was submitted to


def test_llm_parsing_and_cost():
    def post(url, payload, headers=None):
        assert headers["x-api-key"] == "k" and "sonnet" in payload["model"] or "haiku" in payload["model"]
        return {"content": [{"text": 'sure {"answers": {"AnSwEr0001": "12"}, "confidence": 0.9}'}],
                "usage": {"input_tokens": 1000, "output_tokens": 200}}
    s = AnthropicSolver("k", {"cheap": "claude-haiku-5-5", "strong": "claude-sonnet-5-5"}, post=post)
    r = s.solve({"question_text": "q", "fields": [{"name": "AnSwEr0001", "type": "text"}], "attempts_remaining": None})
    assert r["answers"] == {"AnSwEr0001": "12"} and r["model"] == "claude-haiku-5-5"
    assert r["usd"] == pytest.approx(cost("claude-haiku-5-5", 1000, 200))


def test_telegram_allowlist_and_stop(tmp_path):
    cfg = load_config(data_dir=tmp_path / "d", logs_dir=tmp_path / "l")
    sent = []
    def post(url, payload, headers=None):
        if url.endswith("getUpdates"):
            return {"result": [{"update_id": 1, "message": {"chat": {"id": 666}, "text": "/stop"}},
                               {"update_id": 2, "message": {"chat": {"id": 42}, "text": "/stop"}}]}
        sent.append(payload); return {}
    t = TelegramNotifier("tok", 42, cfg, ConsoleFileNotifier(cfg.logs_dir), post)
    assert t.poll_commands() == ["/stop"] and cfg.stop_file.exists()
    assert all(m["chat_id"] == 42 for m in sent)
    cfg.stop_file.unlink()
    t.post = lambda *a, **k: {"result": [{"update_id": 3, "message": {"chat": {"id": 666}, "text": "/stop"}}]}
    assert t.poll_commands() == [] and not cfg.stop_file.exists()


def test_daemon_opens_browser_only_for_a_cycle(cfg, monkeypatch):
    from contextlib import contextmanager
    from types import SimpleNamespace
    from webwork_bot import scheduler
    from webwork_bot.db import DB

    class Stop(Exception):
        pass

    script = [[], ["/scan"], []]
    timeouts, opened, sent = [], [], []

    def poll(db=None, timeout=0):
        timeouts.append(timeout)
        if not script:
            raise Stop
        return script.pop(0)

    @contextmanager
    def open_nav():
        opened.append(1)
        yield object()

    monkeypatch.setattr(scheduler, "run_cycle", lambda *a, **k: {"ok": True})
    notifier = SimpleNamespace(poll_commands=poll, send=lambda k, m: sent.append(m))
    try:
        scheduler.daemon(cfg, open_nav, DB(cfg.db_path), notifier, None)
    except Stop:
        pass
    assert opened == [1]                      # idle polls never opened a browser; /scan opened one
    assert all(t > 0 for t in timeouts[:2])   # idle uses Telegram long-polling, not a busy loop
    assert sent == ["scan started", "scan finished"]
