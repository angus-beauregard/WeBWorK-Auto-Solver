from __future__ import annotations
import argparse
import logging
import sys
from contextlib import contextmanager
from playwright.sync_api import sync_playwright
from . import auth
from .config import load_config
from .db import DB
from .navigation import Navigator
from .notify import ConsoleFileNotifier
from .telegram import make_notifier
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

    @contextmanager
    def open_nav():
        with sync_playwright() as pw:
            sess = auth.WebworkSession(cfg, pw, creds=creds, route_handler=handler)
            try:
                yield Navigator(sess)
            finally:
                sess.close()

    if a.live_readonly:
        with sync_playwright() as pw:
            return live_readonly(cfg, pw)
    if a.daemon:
        daemon(cfg, open_nav, db, notifier, solver)  # browser is started per cycle, not kept idle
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
