from webwork_bot.calibrate import calibrate, tags
from webwork_bot.db import DB


class StubNav:
    def past_assignments(self): return [{"name": "Old", "url": "u/Old/"}]
    def open_assignment(self, url): return [{"url": "u/Old/1/"}, {"url": "u/Old/2/"}]
    def read_problem(self, url):
        ok = url.endswith("1/")
        return {"score_pct": 100 if ok else 0, "question_text": "q", "fields": [{"name": "AnSwEr0001", "type": "formula"}],
                "previous_answers": {"AnSwEr0001": "-(sqrt(x^2+4)/(4x))"}}


def test_tags():
    assert {"sqrt", "fraction", "power"} <= set(tags("-(sqrt(x^2+4)/(4x))"))


def test_calibrate(tmp_path):
    db = DB(tmp_path / "t.db")
    r = calibrate(StubNav(), db, tmp_path)
    assert r["examples"] == 1  # only the 100% problem counts
    assert "sqrt" in (tmp_path / "ANSWER_FORMATS.md").read_text()
    assert any(k.startswith("example:") for k in db.notes())
