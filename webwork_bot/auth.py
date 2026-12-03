from __future__ import annotations
import json
import logging
import os
import time
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit
from pathlib import Path
from . import selectors as S
from .config import Config
from .redact import register_secret

log = logging.getLogger(__name__)


class LoginBlocked(Exception):
    pass


class LoginBackoff(Exception):
    def __init__(self, wait: float):
        super().__init__(f"login backoff active for {wait:.0f}s")
        self.wait = wait


def load_creds(path: str | None = None) -> tuple[str, str]:
    p = Path(path or os.environ.get("WEBWORK_CREDS_FILE", "/run/secrets/webwork_creds"))
    lines = p.read_text().splitlines()
    if len(lines) < 2 or not lines[0] or not lines[1]:
        raise ValueError("creds file must have username line then password line")
    register_secret(lines[1])
    return lines[0], lines[1]


class BackoffState:
    def __init__(self, cfg: Config, clock=time.time):
        self.cfg, self.clock = cfg, clock

    def _load(self) -> dict:
        f = self.cfg.login_state_file
        return json.loads(f.read_text()) if f.exists() else {"failures": 0, "next_allowed": 0}

    def check(self) -> None:
        if self.cfg.blocked_file.exists():
            raise LoginBlocked("LOGIN_BLOCKED flag present")
        st = self._load()
        if st["next_allowed"] > self.clock():
            raise LoginBackoff(st["next_allowed"] - self.clock())

    def failure(self) -> None:
        st = self._load()
        st["failures"] += 1
        st["next_allowed"] = self.clock() + self.cfg.backoff_base * (2 ** (st["failures"] - 1))
        self.cfg.login_state_file.write_text(json.dumps(st))
        if st["failures"] >= self.cfg.max_login_failures:
            self.cfg.blocked_file.write_text("login failed repeatedly; delete this file after checking credentials\n")
            raise LoginBlocked(f"{st['failures']} failed logins")

    def success(self) -> None:
        self.cfg.login_state_file.write_text(json.dumps({"failures": 0, "next_allowed": 0}))


def _skip_heavy(route) -> None:
    """Images, fonts and media are never needed to read or fill a problem (graph images use ctx.request)."""
    if route.request.resource_type in ("image", "media", "font"):
        route.abort()
    else:
        route.fallback()


def https_origin(url: str) -> tuple[str, int]:
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username is not None:
        raise LoginBlocked("login requires an HTTPS course origin")
    return parsed.hostname, parsed.port or 443


class WebworkSession:
    """Owns a Playwright browser context. Reuses saved session cookies; re-logs in when expired."""

    def __init__(self, cfg: Config, pw, creds=None, route_handler=None, headless=True, clock=time.time):
        self.cfg, self.creds, self.backoff = cfg, creds, BackoffState(cfg, clock)
        args = ["--disable-gpu", "--disable-extensions", "--disable-background-networking", "--mute-audio"]
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            args.append("--no-sandbox")
        self.browser = pw.chromium.launch(headless=headless, args=args)
        kw = {}
        if cfg.session_file.exists():
            kw["storage_state"] = str(cfg.session_file)
        self.ctx = self.browser.new_context(**kw)
        if route_handler:
            self.ctx.route("**/*", route_handler)
        self.ctx.route("**/*", _skip_heavy)  # registered last, so it runs first; the rest falls through
        self.page = self.ctx.new_page()
        self.page.set_default_timeout(30000)

    def close(self) -> None:
        self.ctx.close()
        self.browser.close()

    def _save_state(self) -> None:
        with NamedTemporaryFile(dir=self.cfg.session_file.parent, mode="w", delete=False) as f:
            temporary = Path(f.name)
            try:
                json.dump(self.ctx.storage_state(), f)
                f.close()
                temporary.replace(self.cfg.session_file)
            finally:
                temporary.unlink(missing_ok=True)

    def goto(self, url: str) -> str:
        """Navigate; transparently log in if redirected to / shown the login form."""
        self.page.goto(url)
        html = self.page.content()
        if S.is_login_page(html):
            self.login()
            self.page.goto(url)
            html = self.page.content()
            if S.is_login_page(html):
                raise LoginBlocked("still on login page after login")
        return html

    def login(self) -> None:
        self.backoff.check()
        origin = https_origin(self.cfg.base_url)
        if self.creds is None:
            self.creds = load_creds()
        user, pw = self.creds
        register_secret(pw)
        self.page.goto(self.cfg.base_url + "/")
        if not S.is_login_page(self.page.content()):
            return
        form = self.page.locator(S.LOGIN_PASS).evaluate(
            """(field, selector) => {
                const form = field.form;
                if (!form) return null;
                const submit = document.querySelector(selector);
                return {
                    action: submit?.hasAttribute('formaction') ? submit.formAction : form.action,
                    method: submit?.hasAttribute('formmethod') ? submit.formMethod : form.method
                };
            }""", S.LOGIN_BTN
        )
        if (https_origin(self.page.url) != origin or not form or form["method"] != "post"
                or https_origin(form["action"]) != origin):
            raise LoginBlocked("login form must POST to the configured course origin")
        self.page.fill(S.LOGIN_USER, user)
        self.page.fill(S.LOGIN_PASS, pw)
        self.page.click(S.LOGIN_BTN)
        self.page.wait_for_load_state()
        if S.is_login_page(self.page.content()):
            log.warning("login failed (%s)", S.login_error(self.page.content()))
            self.backoff.failure()
            raise LoginBackoff(self.cfg.backoff_base)
        self.backoff.success()
        self._save_state()
        log.info("login ok")
