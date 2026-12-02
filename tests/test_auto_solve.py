from types import SimpleNamespace

from webwork_bot import auto_solve
from conftest import REAL_PACE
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


def test_pacing_waits_then_fast_mode_skips_it(tmp_path, monkeypatch):
    cfg = load_config(data_dir=tmp_path / "data", logs_dir=tmp_path / "logs")
    cfg.pacing_min = cfg.pacing_max = 30
    slept = []
    monkeypatch.setattr(auto_solve, "_sleep", lambda s: (slept.append(s), cfg.data_dir.joinpath("x").touch())[0] and None)
    calls = []
    clock = iter(range(0, 1000, 10))
    monkeypatch.setattr(auto_solve.time, "monotonic", lambda: next(clock))
    REAL_PACE(cfg, None, SimpleNamespace())
    assert slept  # waited
    slept.clear()
    cfg.fast_file.write_text("fast")
    REAL_PACE(cfg, None, SimpleNamespace())
    assert not slept


def test_assignment_complete_alert_sent_once(tmp_path, monkeypatch):
    from webwork_bot.assignment import solve_assignment
    monkeypatch.setenv("WEBWORK_AUTO_SOLVE", "1")
    monkeypatch.setenv("WEBWORK_ALLOW_SUBMIT", "1")
    cfg = load_config(data_dir=tmp_path / "data", logs_dir=tmp_path / "logs")
    db = DB(cfg.db_path)
    detail = {"question_text": "q", "has_preview": True, "fields": [], "attempts_used": 1,
              "score_pct": 100, "unlimited_attempts": True, "set_closed": False}
    nav = SimpleNamespace(open_assignment=lambda url: [{"url": "u1", "name": "P1"}], read_problem=lambda u: detail)
    msgs = []
    notifier = SimpleNamespace(send=lambda k, m: msgs.append((k, m)))
    a = {"url": "https://x/Set/", "name": "Set"}
    solve_assignment(cfg, nav, db, None, notifier, a)
    solve_assignment(cfg, nav, db, None, notifier, a)
    assert [k for k, _ in msgs] == ["assignment_complete"]
