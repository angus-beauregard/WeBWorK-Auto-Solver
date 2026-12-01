from pathlib import Path
from webwork_bot import selectors as S

F = Path(__file__).parent.parent / "fixtures" / "site"


def test_sets():
    sets = S.parse_sets((F / "sets.html").read_text(), "https://h/webwork2/NYBpc/")
    assert [s["status"] for s in sets] == ["open", "closed", "upcoming"]
    assert sets[0]["due_iso"] == "2026-12-05T23:59:00"
    assert sets[0]["url"] == "https://h/webwork2/NYBpc/Derivatives_1/"


def test_problem_list():
    ps = S.parse_problem_list((F / "set_open.html").read_text(), "https://h/webwork2/NYBpc/Derivatives_1/")
    assert [(p["attempts_used"], p["attempts_remaining"], p["score_pct"]) for p in ps] == [(0, None, 0), (1, 0, 0), (1, 2, 50)]


def test_problem_fields():
    h = (F / "problem.html").read_text().replace("<!--USED-->", "1").replace("<!--REMAINING-->", "You have 2 attempts remaining.").replace("<!--SCORE-->", "50")
    p = S.parse_problem(h)
    assert (p["attempts_used"], p["attempts_remaining"], p["score_pct"]) == (1, 2, 50)
    assert [f["type"] for f in p["fields"]] == ["text", "formula", "mc"]
    assert p["has_preview"]


def test_login_page_detect():
    assert S.is_login_page((F / "login.html").read_text())
    assert not S.is_login_page((F / "sets.html").read_text())


def test_results_table():
    h = (F / "results.html").read_text().replace("<!--E1-->", "12").replace("<!--E2-->", "3x^2").replace("<!--P1-->", "12").replace("<!--P2-->", "3x^2")
    r = S.parse_attempt_results(h)
    assert r[0]["entered"] == "12" and r[1]["preview"] == "3x^2"


def test_no_submit_in_package():
    for f in (Path(__file__).parent.parent / "webwork_bot").rglob("*.py"):
        if "sim" in f.parts or f.name == "submit.py":
            continue
        assert "submitAnswers" not in f.read_text() and "checkAnswers" not in f.read_text(), f
