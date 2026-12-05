"""Full assignment loop with attempt budgeting, escalation and stop conditions."""
from __future__ import annotations
import logging
from . import submit as sub
from .auto_solve import auto_enabled, solve_automatically
from .stop import is_stopped

log = logging.getLogger(__name__)
MAX_ANGLES = 3


class CapReached(Exception):
    pass


def check_caps(cfg, db, assignment_spent: float, question_spent: float) -> None:
    if db.month_spend() >= cfg.caps["monthly_usd"]:
        raise CapReached("monthly cap")
    if assignment_spent >= cfg.caps["per_assignment_usd"]:
        raise CapReached("per-assignment cap")
    if question_spent >= cfg.caps["per_question_usd"]:
        raise CapReached("per-question cap")


def solve_question(cfg, nav, db, solver, notifier, a_url: str, q: dict, spent: dict, handoff=None) -> str:
    """Review candidates or run the bounded test loop on unlimited-attempt questions."""
    detail = nav.read_problem(q["url"])
    if detail["set_closed"] or detail["score_pct"] >= 100:
        return "done"
    if not detail["unlimited_attempts"] or is_stopped(cfg):
        return "skipped"
    if auto_enabled():
        return solve_automatically(cfg, nav, db, solver, notifier, a_url, q, detail,
                                   fallback=handoff.solve if handoff else None)
    qd = {**detail, "name": q["name"], "url": q["url"]}
    if getattr(solver, "review_only", False):
        result = solver.solve(qd)
        if result:
            notifier.send("review_needed", f"{q['name']}: {result['answers']}\n{q['url']}")
        else:
            notifier.send("help_needed", f"{q['name']}: no local candidate\n{q['url']}")
        return "skipped"

    qspent, feedback = 0.0, ""
    for angle in range(MAX_ANGLES):
        if is_stopped(cfg):
            return "skipped"
        try:
            check_caps(cfg, db, spent["usd"], qspent)
        except CapReached as e:
            notifier.send("help_needed", f"{q['name']}: stopped ({e})")
            return "cap"
        res = solver.solve(qd, angle=angle, feedback=feedback)
        if not res or not res.get("answers"):
            break
        spent["usd"] += res.get("usd", 0.0)
        qspent += res.get("usd", 0.0)
        db.record_spend(res.get("model", "?"), res.get("tokens", 0), res.get("usd", 0.0), a_url)
        prev = nav.preview(q["url"], res["answers"])
        if sum(1 for r in prev if r["entered"]) < len(res["answers"]):
            feedback = "preview showed empty/invalid entry"
            continue  # free retry with a different angle
        if not sub.submit_enabled():
            db.upsert_question(a_url, {**q, "attempts_used": detail["attempts_used"],
                               "attempts_remaining": detail["attempts_remaining"], "score_pct": detail["score_pct"]}, None)
            notifier.send("dry_run", f"{q['name']}: would submit {res['answers']} (submission disabled)")
            return "skipped"
        out = sub.submit(nav, q["url"], res["answers"])
        db.upsert_question(a_url, {**q, "attempts_used": out["attempts_used"],
                           "attempts_remaining": out["attempts_remaining"], "score_pct": out["score_pct"]}, None)
        if out["score_pct"] >= 100:
            return "done"
        feedback = f"score {out['score_pct']}%"
        if not out["unlimited_attempts"]:
            break
    notifier.send("help_needed", f"{q['name']}: unsolved after bounded attempts; needs you")
    return "skipped"


def solve_assignment(cfg, nav, db, solver, notifier, a: dict, handoff=None) -> dict:
    spent = {"usd": 0.0}
    out = {"done": 0, "skipped": 0, "cap": 0}
    for q in nav.open_assignment(a["url"]):
        r = solve_question(cfg, nav, db, solver, notifier, a["url"], q, spent, handoff=handoff)
        out[r] += 1
        if r == "cap":
            break
    if auto_enabled():
        mark = f"complete:{a['url']}"
        if out["done"] and not out["skipped"] and not out["cap"]:
            if not db.get_meta(mark) and notifier.send(
                    "assignment_complete", f"{a['name']}: all {out['done']} questions at 100%.") is not False:
                db.set_meta(mark, "1")
        else:
            db.set_meta(mark, "")
    else:
        notifier.send("assignment_complete" if not out["skipped"] and not out["cap"] else "assignment_partial",
                      f"{a['name']}: {out}, spent ${spent['usd']:.3f}")
    return out
