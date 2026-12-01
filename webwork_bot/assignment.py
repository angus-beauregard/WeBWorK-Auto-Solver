"""Full assignment loop with attempt budgeting, escalation and stop conditions."""
from __future__ import annotations
import logging
from . import submit as sub
from .stop import is_stopped

log = logging.getLogger(__name__)
MAX_ANGLES = 3
MIN_CONF_LOW_ATTEMPT = 0.8


class CapReached(Exception):
    pass


def check_caps(cfg, db, assignment_spent: float, question_spent: float) -> None:
    if db.month_spend() >= cfg.caps["monthly_usd"]:
        raise CapReached("monthly cap")
    if assignment_spent >= cfg.caps["per_assignment_usd"]:
        raise CapReached("per-assignment cap")
    if question_spent >= cfg.caps["per_question_usd"]:
        raise CapReached("per-question cap")


def solve_question(cfg, nav, db, solver, notifier, a_url: str, q: dict, spent: dict) -> str:
    """Returns 'done' | 'skipped' | 'cap'. Preview (free) before every submit; never guess on low attempts."""
    detail = nav.read_problem(q["url"])
    if detail["set_closed"] or detail["score_pct"] >= 100:
        return "done"
    rem = detail["attempts_remaining"]
    if rem == 0:
        return "skipped"
    low = rem is not None and rem <= 2
    qspent, feedback = 0.0, ""
    for angle in range(MAX_ANGLES):
        if is_stopped(cfg):
            return "skipped"
        try:
            check_caps(cfg, db, spent["usd"], qspent)
        except CapReached as e:
            notifier.send("help_needed", f"{q['name']}: stopped ({e})")
            return "cap"
        qd = {**detail, "name": q["name"], "url": q["url"], "attempts_remaining": rem}
        res = solver.solve(qd, angle=angle, feedback=feedback)
        if not res or not res.get("answers"):
            break
        spent["usd"] += res.get("usd", 0.0)
        qspent += res.get("usd", 0.0)
        db.record_spend(res.get("model", "?"), res.get("tokens", 0), res.get("usd", 0.0), a_url)
        if low and res.get("confidence", 0) < MIN_CONF_LOW_ATTEMPT:
            break  # never guess on low-attempt questions
        prev = nav.preview(q["url"], res["answers"])
        if sum(1 for r in prev if r["entered"]) < len(res["answers"]):
            feedback = "preview showed empty/invalid entry"
            continue  # free retry with a different angle
        if not sub.submit_enabled():
            db.upsert_question(a_url, {**q, "attempts_used": detail["attempts_used"],
                               "attempts_remaining": rem, "score_pct": detail["score_pct"]}, None)
            notifier.send("dry_run", f"{q['name']}: would submit {res['answers']} (submission disabled)")
            return "skipped"
        out = sub.submit(nav, q["url"], res["answers"])
        db.upsert_question(a_url, {**q, "attempts_used": out["attempts_used"],
                           "attempts_remaining": out["attempts_remaining"], "score_pct": out["score_pct"]}, None)
        if out["score_pct"] >= 100:
            return "done"
        rem = out["attempts_remaining"]
        feedback = f"score {out['score_pct']}%"
        low = rem is not None and rem <= 2
        if rem == 0:
            break
    notifier.send("help_needed", f"{q['name']}: unsolved after bounded attempts; needs you")
    return "skipped"


def solve_assignment(cfg, nav, db, solver, notifier, a: dict) -> dict:
    spent = {"usd": 0.0}
    out = {"done": 0, "skipped": 0, "cap": 0}
    for q in nav.open_assignment(a["url"]):
        r = solve_question(cfg, nav, db, solver, notifier, a["url"], q, spent)
        out[r] += 1
        if r == "cap":
            break
    notifier.send("assignment_complete" if not out["skipped"] and not out["cap"] else "assignment_partial",
                  f"{a['name']}: {out}, spent ${spent['usd']:.3f}")
    return out
