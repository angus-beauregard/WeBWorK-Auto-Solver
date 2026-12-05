"""One verified Preview per distinct candidate, with a persistent attempt limit."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import random
import time

from . import submit
from .stop import is_stopped

log = logging.getLogger(__name__)
MAX_ATTEMPTS = 2
# Bump when solver behaviour changes so earlier "needs review" alerts do not block a retry after a deploy.
SOLVER_REVISION = "2"
_sleep = time.sleep


def pace(cfg, db, notifier):
    """Wait a realistic, per-question fixed time before a graded submission (skipped in fast mode)."""
    low, high = sorted((cfg.pacing_min, cfg.pacing_max))
    if high <= 0:
        return
    end = time.monotonic() + random.randint(low, high)
    while time.monotonic() < end:
        if cfg.fast_file.exists() or is_stopped(cfg):
            return
        _sleep(min(5, max(0.0, end - time.monotonic())))
        if hasattr(notifier, "poll_commands"):
            notifier.poll_commands(db=db)  # keep /stop and /fast responsive while waiting


def auto_enabled():
    return os.environ.get("WEBWORK_AUTO_SOLVE") == "1" and submit.submit_enabled()


def question_key(detail):
    fields = [{k: v for k, v in field.items() if k != "value"} for field in detail["fields"]]
    graph = [hashlib.sha256(blob).hexdigest() for blob in detail.get("graph_images", [])]
    data = [detail["question_text"], detail.get("math"), fields, graph]
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def reserve(db, url, key, answers):
    """Reserve the attempt before any possible graded POST, including across restarts."""
    with db.c:
        db.c.execute("BEGIN IMMEDIATE")
        rows = db.c.execute(
            "SELECT answers, status FROM auto_attempts WHERE url=? AND fingerprint=?", (url, key),
        ).fetchall()
        if (len(rows) >= MAX_ATTEMPTS
                or any(row["answers"] == answers or row["status"] != "graded" for row in rows)):
            return False
        db.c.execute("INSERT INTO auto_attempts VALUES(?,?,?,'reserved')", (url, key, answers))
        return True


def preview_accepted(preview, answers):
    # WeBWorK may render a multi-part compound answer in one result row.
    groups = {name.split("_")[1] if name.lower().startswith("multianswer_") else name
              for name in answers}
    return (sum(bool(row["entered"]) for row in preview) >= len(groups)
            and not any(row.get("message") for row in preview))


def solve_automatically(cfg, nav, db, solver, notifier, assignment_url, question, detail, fallback=None):
    url, key = question["url"], question_key(detail)
    notice_key = f"auto_notice:{SOLVER_REVISION}:{url}:{key}"
    if fallback is None and db.get_meta(notice_key):
        return "skipped"

    def report(reason):
        title = assignment_url.rstrip("/").rsplit("/", 1)[-1].replace("_", " ")
        graph_note = "\nThe graphs and choices are on the linked page." if detail.get("graph_sources") else ""
        message = f"{title} · {question['name']}\n{url}\n\n{detail['question_text']}{graph_note}\n\n{reason}"
        if notifier.send("needs review", message) is not False:
            db.set_meta(notice_key, "1")
        return "skipped"

    attempts = db.c.execute("SELECT answers, status FROM auto_attempts WHERE url=? AND fingerprint=?",
                            (url, key)).fetchall()
    count = len(attempts)
    if count >= MAX_ATTEMPTS:
        return report(f"The solver did not reach full credit within {MAX_ATTEMPTS} submissions.")
    feedback = ""
    tried = set()
    if fallback is not None:
        if not detail["has_preview"] or any(row["status"] != "graded" for row in attempts):
            return report("A Preview or a confirmed result for an earlier attempt is required.")
        tried.update(row["answers"] for row in attempts)
    for angle in range(MAX_ATTEMPTS + (fallback is not None)):
        if is_stopped(cfg):
            return "skipped"
        prompt = {**detail, "name": question["name"], "url": url}
        if angle == MAX_ATTEMPTS:
            result = fallback(prompt, feedback)
        else:
            result = solver.solve(prompt, angle=angle, feedback=feedback)
        answers = result.get("answers") if result else None
        if not answers or set(answers) != {field["name"] for field in detail["fields"]}:
            if fallback is not None and angle < MAX_ATTEMPTS:
                continue
            break
        try:
            preview = nav.preview(url, answers) if detail["has_preview"] else []
            if (not preview_accepted(preview, answers)
                    and any("'C' is not defined" in (row.get("message") or "") for row in preview)):
                # This problem grades up to a constant itself; retry the free Preview without "+C".
                answers = {k: v[:-2] if v.endswith("+C") else v for k, v in answers.items()}
                preview = nav.preview(url, answers)
            signature = json.dumps(answers, sort_keys=True)
            if signature in tried:
                if fallback is None:
                    break
                continue
            tried.add(signature)
            confirmed = bool(detail["has_preview"]) and preview_accepted(preview, answers)
        except Exception as error:
            log.warning("Preview failed for %s (%s)", url, type(error).__name__)
            confirmed = False
        if not confirmed:
            if fallback is not None and angle < MAX_ATTEMPTS:
                feedback = "WeBWorK Preview rejected the local answer."
                continue
            return report("WeBWorK Preview did not confirm all the answer fields. No answer was submitted in this check.")
        pace(cfg, db, notifier)
        if is_stopped(cfg):
            return "skipped"
        if not reserve(db, url, key, signature):
            return report("The solver has no new answer to try, or an earlier submission needs to be checked.")
        status = "uncertain"
        try:
            result = submit.submit(nav, url, answers, expected_problem=detail)
            if result["attempts_used"] > detail["attempts_used"]:
                status = "graded"
        except submit.SubmitForbidden as error:
            return report(f"Submission was blocked. {error}.")
        except Exception as error:
            log.warning("Unconfirmed automatic attempt for %s (%s)", url, type(error).__name__)
        finally:
            with db.c:
                db.c.execute("UPDATE auto_attempts SET status=? WHERE url=? AND fingerprint=? AND answers=?",
                             (status, url, key, signature))
        if status != "graded":
            return report("WeBWorK did not confirm the attempt. Check the recorded result before trying again.")
        db.upsert_question(assignment_url, {**question, **result})
        log.info("WeBWorK recorded %s%% for automatic attempt on %s", result["score_pct"], url)
        if result["score_pct"] >= 100:
            return "done"
        count += 1
        feedback = f"WeBWorK recorded {result['score_pct']}%."
        detail = nav.read_problem(url)
        if detail["set_closed"] or not detail["unlimited_attempts"] or question_key(detail) != key:
            break
        if count >= MAX_ATTEMPTS:
            break
    if count >= MAX_ATTEMPTS:
        return report(f"{feedback} The solver reached its {MAX_ATTEMPTS}-attempt limit.".strip())
    return report(f"{feedback} The solver has no different supported answer to try.".strip() if count
                  else "The local solver could not produce a complete answer.")
