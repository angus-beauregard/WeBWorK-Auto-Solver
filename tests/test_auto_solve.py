from types import SimpleNamespace

from webwork_bot import auto_solve
from webwork_bot.assignment import solve_question
from webwork_bot.config import load_config
from webwork_bot.db import DB


def test_auto_solver_submits_a_candidate_only_once_and_reports_exact_question(tmp_path, monkeypatch):
    monkeypatch.setenv("WEBWORK_AUTO_SOLVE", "1")
    monkeypatch.setenv("WEBWORK_ALLOW_SUBMIT", "1")
    cfg = load_config(data_dir=tmp_path / "data", logs_dir=tmp_path / "logs")
    db = DB(cfg.db_path)
    q = {"url": "https://example.test/Set/1/", "name": "Problem 1"}
    answers = {"AnSwEr0001": "12"}
    detail = {"question_text": "Find the derivative of x^3 at x = 2.", "has_preview": True,
              "fields": [{"name": "AnSwEr0001", "kind": "text"}], "attempts_used": 0,
              "score_pct": 0, "unlimited_attempts": True, "set_closed": False}
    nav = SimpleNamespace(read_problem=lambda url: detail.copy(), preview=lambda *args: [{"entered": "12"}])
    solver = SimpleNamespace(solve=lambda *args, **kwargs: {"answers": answers}, review_only=True)
    messages, submitted = [], []
    notifier = SimpleNamespace(send=lambda event, message: messages.append(message))

    def grade(nav, url, values, expected_problem):
        assert expected_problem["attempts_used"] == 0
        submitted.append(values)
        detail["attempts_used"] += 1
        return detail.copy()

    monkeypatch.setattr(auto_solve.submit, "submit", grade)
    solve_question(cfg, nav, db, solver, notifier, "https://example.test/Set/", q, {})
    solve_question(cfg, nav, DB(cfg.db_path), solver, notifier, "https://example.test/Set/", q, {})
    assert submitted == [answers]
    assert len(messages) == 1 and detail["question_text"] in messages[0]
    assert "0%" in messages[0]


def test_constant_rejected_by_preview_is_dropped_before_submit(tmp_path, monkeypatch):
    monkeypatch.setenv("WEBWORK_AUTO_SOLVE", "1")
    monkeypatch.setenv("WEBWORK_ALLOW_SUBMIT", "1")
    cfg = load_config(data_dir=tmp_path / "data", logs_dir=tmp_path / "logs")
    db = DB(cfg.db_path)
    q = {"url": "https://example.test/Set/9/", "name": "Problem 9"}
    detail = {"question_text": "Evaluate the indefinite integral.", "has_preview": True,
              "fields": [{"name": "AnSwEr0001", "kind": "text"}], "attempts_used": 0,
              "score_pct": 0, "unlimited_attempts": True, "set_closed": False}

    def preview(url, values):
        if values["AnSwEr0001"].endswith("+C"):
            return [{"entered": values["AnSwEr0001"], "message": "Variable 'C' is not defined in this context"}]
        return [{"entered": values["AnSwEr0001"]}]

    nav = SimpleNamespace(read_problem=lambda url: detail.copy(), preview=preview)
    solver = SimpleNamespace(solve=lambda *a, **k: {"answers": {"AnSwEr0001": "x^2/2+C"}}, review_only=True)
    submitted = []

    def grade(nav, url, values, expected_problem):
        submitted.append(values)
        return {**detail, "attempts_used": 1, "score_pct": 100}

    monkeypatch.setattr(auto_solve.submit, "submit", grade)
    notifier = SimpleNamespace(send=lambda *a: None)
    solve_question(cfg, nav, db, solver, notifier, "https://example.test/Set/", q, {})
    assert submitted == [{"AnSwEr0001": "x^2/2"}]
