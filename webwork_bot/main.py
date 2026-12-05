from __future__ import annotations
import argparse
import hashlib
import os
import logging
import sys
from threading import Event, RLock
from contextlib import contextmanager
from dataclasses import replace
from playwright.sync_api import sync_playwright
from . import auth
from .config import load_config
from .db import DB
from .navigation import Navigator
from .notify import ConsoleFileNotifier
from .telegram import _secret, make_notifier
from .redact import setup_logging
from .scheduler import daemon, run_cycle
from .solver import make_solver


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="webwork_bot")
    ap.add_argument("--simulate", action="store_true", help="fake site, no network")
    ap.add_argument("--once", action="store_true", help="single detection cycle then exit")
    ap.add_argument("--daemon", action="store_true")
    ap.add_argument("--live-readonly", action="store_true", help="login, list, parse one assignment; writes verify.log")
    ap.add_argument("--calibrate", action="store_true", help="read-only crawl of closed sets to learn answer formats")
    ap.add_argument("--config")
    ap.add_argument("--data-dir")
    a = ap.parse_args(argv)
    ov = {}
    if a.data_dir:
        ov["data_dir"] = a.data_dir
    if a.simulate:
        from .sim.site import SIM_BASE
        ov["base_url"] = SIM_BASE
        ov.setdefault("data_dir", "data/simulate")
        ov["logs_dir"] = "logs/simulate"
    cfg = load_config(a.config, **ov)
    setup_logging(cfg.logs_dir)
    log = logging.getLogger("main")
    db = DB(cfg.db_path)
    notifier = ConsoleFileNotifier(cfg.logs_dir) if a.simulate else make_notifier(cfg)
    solver = make_solver(cfg, db)
    creds = handler = None
    if a.simulate:
        from .sim.site import FakeSite, SIM_USER, SIM_PASS
        site = FakeSite()
        handler, creds = site.handle, (SIM_USER, SIM_PASS)

    browser_lock = RLock()

    @contextmanager
    def open_nav(course_cfg=cfg):
        with browser_lock, sync_playwright() as pw:
            sess = auth.WebworkSession(course_cfg, pw, creds=creds, route_handler=handler)
            try:
                yield Navigator(sess)
            finally:
                sess.close()

    data_only = os.environ.get("WEBWORK_MCP_READ_ONLY") == "1"
    if data_only and (not a.daemon or a.simulate or a.live_readonly or a.calibrate):
        ap.error("WEBWORK_MCP_READ_ONLY requires the MCP daemon.")
    if a.live_readonly:
        with sync_playwright() as pw:
            return live_readonly(cfg, pw)
    if a.daemon:
        token = None if a.simulate else _secret("mcp_token")
        if data_only and not token:
            ap.error("WEBWORK_MCP_READ_ONLY requires an MCP token.")
        if token:
            from .auto_solve import auto_enabled
            from .mcp_server import HomeworkJobs, start_server
            from .mcp_data import CourseworkData, DataUnavailable
            from .stop import is_stopped

            jobs = None if data_only else HomeworkJobs(lambda: auto_enabled() and not is_stopped(cfg))
            @contextmanager
            def open_read_nav(course_url):
                if not browser_lock.acquire(blocking=False):
                    raise DataUnavailable("The Pi is already accessing WeBWorK. Try again after the current operation.")
                try:
                    course_cfg = cfg
                    if course_url != cfg.base_url:
                        course_key = hashlib.sha256(course_url.encode()).hexdigest()
                        data_dir = cfg.data_dir / "courses" / course_key
                        data_dir.mkdir(parents=True, exist_ok=True)
                        course_cfg = replace(cfg, base_url=course_url, data_dir=data_dir)
                    try:
                        with open_nav(course_cfg) as nav:
                            yield nav
                    except (auth.LoginBlocked, auth.LoginBackoff) as error:
                        raise DataUnavailable("WeBWorK did not grant access to this course or login is on cooldown.") from error
                finally:
                    browser_lock.release()

            coursework = CourseworkData(open_read_nav, cfg.base_url, cfg.timezone, cfg.data_dir / "courses.json")
            server = start_server(jobs, token, coursework)
            try:
                if data_only:
                    Event().wait()
                else:
                    daemon(cfg, open_nav, db, notifier, solver, jobs=jobs, handoff=jobs)
            finally:
                server.shutdown()
                server.server_close()
        else:
            daemon(cfg, open_nav, db, notifier, solver)
    else:
        with open_nav() as nav:
            if a.calibrate:
                from .calibrate import calibrate
                print(calibrate(nav, db, cfg.data_dir))
            else:
                log.info("cycle result: %s", run_cycle(cfg, nav, db, notifier, solver, heartbeat=True))
    return 0


def live_readonly(cfg, pw) -> int:
    """Run by the USER on the Pi/laptop. Never submits. Output: verify.log (no secrets)."""
    lines = []
    try:
        sess = auth.WebworkSession(cfg, pw)
        nav = Navigator(sess)
        sets = nav.list_assignments()
        lines.append(f"login OK; {len(sets)} sets")
        for s in sets:
            lines.append(f"  {s['status']:9} {s['name']} due={s['due_raw']}")
        open_sets = [s for s in sets if s["status"] == "open"] or sets
        if open_sets:
            probs = nav.open_assignment(open_sets[0]["url"])
            lines.append(f"{open_sets[0]['name']}: {len(probs)} problems")
            if probs:
                p = nav.read_problem(probs[0]["url"])
                lines.append(f"  first problem: used={p['attempts_used']} remaining={p['attempts_remaining']} "
                             f"score={p['score_pct']} fields={[(f['name'], f['type']) for f in p['fields']]}")
        sess.close()
        ok = 0
    except Exception as e:
        lines.append(f"FAILED: {type(e).__name__}: {e}")
        ok = 1
    from .redact import redact
    open("verify.log", "w").write(redact("\n".join(lines)) + "\n")
    print("\n".join(lines))
    return ok


if __name__ == "__main__":
    sys.exit(main())
