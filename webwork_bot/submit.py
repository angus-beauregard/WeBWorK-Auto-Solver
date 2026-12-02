"""Submit a single problem on an open set with explicitly unlimited attempts."""
from __future__ import annotations
import os
from . import selectors as S
from .navigation import Answer

SUBMIT_BTN = 'input[name="submitAnswers"]'


class SubmitForbidden(RuntimeError):
    pass


def submit_enabled() -> bool:
    return os.environ.get("WEBWORK_ALLOW_SUBMIT") == "1"


def submit(nav, url: str, answers: dict[str, Answer], *, expected_problem: dict | None = None) -> dict:
    """Fill + submit one question page once. Returns re-read problem state (score, attempts)."""
    if not submit_enabled():
        raise SubmitForbidden("WEBWORK_ALLOW_SUBMIT=1 not set")
    pre = nav.read_problem(url)
    if pre["set_closed"]:
        raise SubmitForbidden("set is closed")
    if not pre["unlimited_attempts"]:
        raise SubmitForbidden("question does not explicitly allow unlimited attempts")
    if expected_problem is not None:
        for key in ("question_text", "fields", "attempts_used", "score_pct"):
            if pre[key] != expected_problem[key]:
                raise SubmitForbidden("question changed since review")
        for key in ("graph_sources", "graph_images"):
            if pre.get(key) != expected_problem.get(key):
                raise SubmitForbidden("graph changed since review")
        if set(answers) != {field["name"] for field in pre["fields"]}:
            raise SubmitForbidden("reviewed answers must cover all fields")
    nav.fill(answers)
    page = nav.s.page
    page.click(SUBMIT_BTN)
    page.wait_for_load_state()
    post = S.parse_problem(page.content())
    post["results"] = S.parse_attempt_results(page.content())
    post["url"] = url
    return post
