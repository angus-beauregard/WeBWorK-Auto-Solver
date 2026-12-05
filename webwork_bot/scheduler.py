from __future__ import annotations
import logging
import random
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from . import auth
from .config import Config
from .db import DB
from .navigation import Navigator
from .stop import is_stopped
from .auto_solve import auto_enabled

log = logging.getLogger(__name__)


def run_cycle(cfg: Config, nav: Navigator, db: DB, notifier, solver, heartbeat: bool = False, handoff=None) -> dict:
    """One detection pass: login, list, diff, record question state. M1 never solves/submits."""
    if is_stopped(cfg):
        log.warning("STOP/LOGIN_BLOCKED present; cycle skipped")
        return {"skipped": True}
    sets = nav.list_assignments()
    new = db.sync_assignments(sets)
    summary = {"sets": len(sets), "new": [], "problems": 0}
    for a in new:
        probs = nav.open_assignment(a["url"])
        for p in probs:
            detail = nav.read_problem(p["url"])
            types = sorted({f["type"] for f in detail["fields"]})
            db.upsert_question(a["url"], {**p, "attempts_used": detail["attempts_used"],
                               "attempts_remaining": detail["attempts_remaining"], "score_pct": detail["score_pct"]},
                               ",".join(types))
        summary["problems"] += len(probs)
        if not auto_enabled():
            notifier.send("assignment_started", f"{a['name']}: {len(probs)} questions, due {a['due_raw'] or 'unknown'}")
        db.mark_announced(a["url"])
        summary["new"].append(a["name"])
    from .solver import NoOpSolver
    if solver is not None and not isinstance(solver, NoOpSolver):
        from .assignment import solve_assignment
        for a in [x for x in sets if x["status"] == "open"]:
            summary.setdefault("solved", {})[a["name"]] = solve_assignment(cfg, nav, db, solver, notifier, a, handoff=handoff)
    if heartbeat and not auto_enabled():
        notifier.send("heartbeat", f"alive; {len(sets)} sets seen, {summary['problems']} new questions")
    db.set_meta("last_cycle", datetime.now().isoformat())
    return summary


def _daily_time(day: datetime, cfg: Config) -> datetime:
    h, m = map(int, cfg.nightly_time.split(":"))
    offset = random.Random(day.date().isoformat()).randrange(cfg.window_minutes) if cfg.window_minutes > 0 else 0
    return day.replace(hour=h, minute=m, second=0, microsecond=0) + timedelta(minutes=offset)


def next_run(now: datetime, cfg: Config) -> datetime:
    """Earlier of: next daily check (random-but-stable minute in the morning window) and the optional poll tick."""
    tz = ZoneInfo(cfg.timezone)
    now = now.astimezone(tz)
    daily = _daily_time(now, cfg)
    if daily <= now:
        daily = _daily_time(now + timedelta(days=1), cfg)
    if cfg.poll_hours <= 0:
        return daily
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    k = int((now - midnight).total_seconds() // (cfg.poll_hours * 3600)) + 1
    return min(daily, midnight + timedelta(hours=k * cfg.poll_hours))


def is_heartbeat_time(t: datetime, cfg: Config) -> bool:
    h, m = map(int, cfg.heartbeat_time.split(":"))
    t = t.astimezone(ZoneInfo(cfg.timezone))
    return (t.hour, t.minute) == (h, m)


def daemon(cfg, open_nav, db, notifier, solver, sleep=time.sleep, jobs=None, handoff=None) -> None:
    """Idle cheaply (Telegram long-poll, no browser); open the browser only for a cycle.

    `open_nav` is a factory returning a context manager that yields a Navigator."""
    tz = ZoneInfo(cfg.timezone)
    t = next_run(datetime.now(tz), cfg)
    polls = hasattr(notifier, "poll_commands")
    while True:
        waiting = (t - datetime.now(tz)).total_seconds()
        idle = waiting > 0 or is_stopped(cfg)
        if polls:
            commands = notifier.poll_commands(db=db, timeout=int(min((5 if jobs else 50), max(1, waiting))) if idle else 0)
        else:
            commands = []
            if idle:
                sleep(min((5 if jobs else 60), max(1, waiting)))
        triggered = set(commands) & {"/scan", "/resume", "/fast"}
        requested = jobs is not None and not is_stopped(cfg) and jobs.take()
        if is_stopped(cfg):
            if requested:
                jobs.finish({"skipped": True})
            continue
        if datetime.now(tz) < t and not triggered and not requested:
            continue
        manual = bool(set(commands) & {"/scan", "/fast"})
        if manual:
            notifier.send("scan", "scan started" + (" (fast mode: no delays)" if cfg.fast_file.exists() else ""))
        try:
            with open_nav() as nav:
                result = run_cycle(cfg, nav, db, notifier, solver, heartbeat=is_heartbeat_time(t, cfg),
                                   handoff=handoff if requested else None)
            if requested:
                jobs.finish(result)
            log.info("cycle result: %s", result)
        except auth.LoginBlocked as e:
            notifier.send("help_needed", f"login blocked: {e}")
            cfg.stop_file.write_text("auto-paused after login block\n")
        except auth.LoginBackoff as e:
            notifier.send("help_needed", f"login failed; backing off: {e}")
        except Exception as e:  # layout change etc.: pause + notify rather than retry endlessly
            notifier.send("help_needed", f"cycle error: {type(e).__name__}: {e}")
            cfg.stop_file.write_text("auto-paused after error; delete to resume\n")
        finally:
            if requested and jobs.status["state"] == "running":
                jobs.finish()
            cfg.fast_file.unlink(missing_ok=True)
        if manual:
            notifier.send("scan", "scan finished")
        t = next_run(datetime.now(tz), cfg)
