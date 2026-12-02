from types import SimpleNamespace

import pytest

from webwork_bot.assignment import solve_question
from webwork_bot.config import load_config
from webwork_bot.local_math import LocalMathSolver
from webwork_bot.selectors import parse_problem
from webwork_bot.submit import SubmitForbidden, submit


@pytest.mark.parametrize(("prompt", "expected"), [
    ("Find the derivative of f(x) = x^3 at x = 2. Enter a number.", "12"),
    ("Evaluate the integral ∫_(0)^(sqrt(2)/2)2x dx.", "1/2"),
    ("Evaluate the integral ∫1/x dx. Answer: + C", "ln(abs(x))"),
    ("Evaluate the integral ∫xarctan(x)dx.", "x^2*arctan(x)/2 - x/2 + arctan(x)/2+C"),
    ("Solve the separable differential equation 4x - 2y(dy)/(dx) = 0. "
     "Subject to the initial condition: y(0) = -3. y =", "-sqrt(2*x^2 + 9)"),
    ("Evaluate the integral ∫_(0)^(1)1/x dx.", None),
    ("For this integral, choose a method. Do not evaluate ∫x dx.", None),
    ("Find the derivative of f(x) = x.__class__.", None),
])
def test_symbolic_solver(prompt, expected):
    q = {"question_text": prompt, "fields": [{"name": "AnSwEr0001", "kind": "text"}]}
    result = LocalMathSolver().solve(q)
    assert (result and result["answers"]["AnSwEr0001"]) == expected


@pytest.mark.parametrize("summary", ["", "You have 5 attempts remaining."])
def test_submit_requires_explicit_unlimited_attempts(monkeypatch, summary):
    monkeypatch.setenv("WEBWORK_ALLOW_SUBMIT", "1")
    p = parse_problem(
        f'<div id="score_summary">{summary}</div>'
        '<div id="problem_body">You have unlimited attempts remaining.</div>'
    )
    nav = SimpleNamespace(read_problem=lambda url: p)
    with pytest.raises(SubmitForbidden, match="explicitly allow unlimited"):
        submit(nav, "https://example.invalid/1/", {"AnSwEr0001": "2"})


def test_real_layout_prefers_score_summary():
    p = parse_problem(
        '<div id="output_summary"></div>'
        '<div id="score_summary">You have attempted this problem 0 times.'
        '<br>You have unlimited attempts remaining.</div>'
    )
    assert p["unlimited_attempts"] is True


def test_local_candidate_stays_in_review_even_with_submission_enabled(tmp_path, monkeypatch):
    monkeypatch.setenv("WEBWORK_ALLOW_SUBMIT", "1")
    cfg = load_config(data_dir=tmp_path / "data", logs_dir=tmp_path / "logs")
    detail = {
        "question_text": "Find the derivative of f(x) = x^3 at x = 2.",
        "fields": [{"name": "AnSwEr0001", "kind": "text"}],
        "set_closed": False,
        "score_pct": 0,
        "unlimited_attempts": True,
    }
    nav = SimpleNamespace(read_problem=lambda url: detail)
    messages = []
    notifier = SimpleNamespace(send=lambda kind, message: messages.append((kind, message)))
    question = {"url": "https://example.invalid/1/", "name": "Problem 1"}
    assert solve_question(cfg, nav, None, LocalMathSolver(), notifier, "", question, {}) == "skipped"
    assert messages[0][0] == "review_needed" and "12" in messages[0][1]
