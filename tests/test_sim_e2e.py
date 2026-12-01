import pytest
from playwright.sync_api import sync_playwright
from webwork_bot import auth
from webwork_bot.db import DB
from webwork_bot.navigation import Navigator
from webwork_bot.notify import ConsoleFileNotifier
from webwork_bot.scheduler import run_cycle
from webwork_bot.sim.site import FakeSite, SIM_BASE, SIM_USER, SIM_PASS
from webwork_bot.config import load_config


@pytest.fixture
def env(tmp_path):
    cfg = load_config(data_dir=tmp_path / "d", logs_dir=tmp_path / "l", base_url=SIM_BASE)
    return cfg


def test_cycle_preview_and_relogin(env):
    cfg = env
    site = FakeSite()
    with sync_playwright() as pw:
        sess = auth.WebworkSession(cfg, pw, creds=(SIM_USER, SIM_PASS), route_handler=site.handle)
        nav = Navigator(sess)
        db, n = DB(cfg.db_path), ConsoleFileNotifier(cfg.logs_dir)
        r = run_cycle(cfg, nav, db, n, None, heartbeat=True)
        assert r["new"] == ["Derivatives_1"] and r["problems"] == 3
        qs = db.questions(f"{SIM_BASE}/Derivatives_1/")
        assert [q["attempts_remaining"] for q in qs] == [None, 0, 2]
        assert run_cycle(cfg, nav, db, n, None)["new"] == []
        # session expiry -> transparent re-login
        site.expire_sessions()
        assert len(nav.list_assignments()) == 3 and site.logins == 2
        # preview works, never submits
        res = nav.preview(f"{SIM_BASE}/Derivatives_1/1/", {"AnSwEr0001": "12", "AnSwEr0002": "3x^2", "AnSwEr0003": "yes"})
        assert res[0]["entered"] == "12" and res[1]["preview"] == "3x^2" and site.previews == 1
        assert site.violations == []
        sess.close()
    assert "assignment_started" in (cfg.logs_dir / "notifications.log").read_text()
    assert oct(cfg.session_file.stat().st_mode)[-3:] == "600"


def test_bad_login_blocks(env):
    cfg = env
    site = FakeSite()
    with sync_playwright() as pw:
        sess = auth.WebworkSession(cfg, pw, creds=("x", "wrong"), route_handler=site.handle, clock=lambda: 10**9)
        nav = Navigator(sess)
        with pytest.raises(auth.LoginBackoff):
            nav.list_assignments()
        sess.close()
