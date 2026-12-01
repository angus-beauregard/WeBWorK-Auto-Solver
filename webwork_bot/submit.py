"""The ONLY module that can consume an attempt. Gated: env WEBWORK_ALLOW_SUBMIT=1 AND open set only."""
from __future__ import annotations
import os
from . import selectors as S

SUBMIT_BTN = 'input[name="submitAnswers"]'


class SubmitForbidden(RuntimeError):
    pass


def submit_enabled() -> bool:
    return os.environ.get("WEBWORK_ALLOW_SUBMIT") == "1"


def submit(nav, url: str, answers: dict[str, str]) -> dict:
    """Fill + submit one question page once. Returns re-read problem state (score, attempts)."""
    if not submit_enabled():
        raise SubmitForbidden("WEBWORK_ALLOW_SUBMIT=1 not set")
    pre = nav.read_problem(url)
    if pre["set_closed"]:
        raise SubmitForbidden("set is closed")
    if pre["attempts_remaining"] == 0:
        raise SubmitForbidden("no attempts remaining")
    nav.fill(answers)
    page = nav.s.page
    page.click(SUBMIT_BTN)
    page.wait_for_load_state()
    post = S.parse_problem(page.content())
    post["results"] = S.parse_attempt_results(page.content())
    post["url"] = url
    return post
