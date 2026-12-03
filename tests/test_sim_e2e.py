from types import SimpleNamespace

import pytest
from playwright.sync_api import Error as PlaywrightError, sync_playwright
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
        assert r["new"] == ["Derivatives 1"] and r["problems"] == 3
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


def test_entry_serializes_expressions_and_choice_groups():
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.set_content("""<form id="problemMainForm">
            <input type="hidden" name="AnSwEr0001" value="old">
            <input name="MuLtIaNsWeR_AnSwEr0001_1">
            <textarea name="AnSwEr0002"></textarea>
            <input type="radio" name="AnSwEr0003" value="first" checked>
            <input type="radio" name="AnSwEr0003" value='second "choice"'>
            <input type="checkbox" name="AnSwEr0004" value="A" checked>
            <input type="checkbox" name="AnSwEr0004" value="B">
            <input type="checkbox" name="AnSwEr0004" value="C">
            <select name="AnSwEr0005"><option>choose</option><option>diverges</option></select>
        </form>""")
        nav = Navigator(SimpleNamespace(page=page, cfg=SimpleNamespace(base_url=SIM_BASE)))
        with pytest.raises(PlaywrightError, match="invalid answer option"):
            nav.fill({"AnSwEr0001": "42", "AnSwEr0005": "absent"})
        assert page.locator('[name="AnSwEr0001"]').input_value() == "old"
        answers = {"AnSwEr0001": "ln(abs(x))+C", "MuLtIaNsWeR_AnSwEr0001_1": "[-1/9,1/9)",
                   "AnSwEr0002": "sqrt(3)/4", "AnSwEr0003": 'second "choice"',
                   "AnSwEr0004": ["B", "C"], "AnSwEr0005": "diverges"}
        nav.fill(answers)
        data = page.locator("form").evaluate("(form) => Array.from(new FormData(form))")
        assert data == [[name, value] for name, answer in answers.items()
                        for value in (answer if isinstance(answer, list) else [answer])]
        nav.fill({"AnSwEr0004": []})
        assert page.locator("input[type=checkbox]:checked").count() == 0
        browser.close()


def test_login_rejects_cross_origin_form_before_filling_password(env):
    def serve_login(route):
        route.fulfill(content_type="text/html", body="""<form id="login_form"
                method="post" action="https://other.invalid/">
            <input name="user"><input type="password" name="passwd">
            <input type="submit">
        </form>""")

    with sync_playwright() as pw:
        sess = auth.WebworkSession(env, pw, creds=(SIM_USER, SIM_PASS), route_handler=serve_login)
        try:
            with pytest.raises(auth.LoginBlocked, match="configured course origin"):
                sess.login()
            assert sess.page.locator('input[name="passwd"]').input_value() == ""
        finally:
            sess.close()
