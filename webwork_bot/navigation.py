"""Read-only navigation tools. No Submit/Check code path exists here by design."""
from __future__ import annotations
from . import selectors as S


class Navigator:
    def __init__(self, session):
        self.s = session
        self.base = session.cfg.base_url + "/"

    def list_assignments(self) -> list[dict]:
        html = self.s.goto(self.base)
        return S.parse_sets(html, self.base)

    def open_assignment(self, url: str) -> list[dict]:
        return S.parse_problem_list(self.s.goto(url), url)

    def read_problem(self, url: str) -> dict:
        p = S.parse_problem(self.s.goto(url))
        p["url"] = url
        return p

    def past_assignments(self) -> list[dict]:
        return [a for a in self.list_assignments() if a["status"] == "closed"]

    def fill(self, answers: dict[str, str]) -> None:
        """Fill fields on the CURRENT page (MathQuill-safe)."""
        page = self.s.page
        for name, val in answers.items():
            sel = f'[name="{name}"]'
            kind = page.get_attribute(sel, "type")
            if kind in ("radio", "checkbox"):
                page.check(f'{sel}[value="{val}"]')
            elif page.evaluate("(s)=>document.querySelector(s).tagName", sel) == "SELECT":
                page.select_option(sel, val)
            else:
                # MathQuill hides the real <input>; set value directly and fire events
                page.evaluate("""([s, v]) => { const e = document.querySelector(s); e.value = v;
                    e.dispatchEvent(new Event('input', {bubbles:true})); e.dispatchEvent(new Event('change', {bubbles:true})); }""", [sel, val])

    def preview(self, url: str, answers: dict[str, str]) -> list[dict]:
        """Fill text fields, click Preview, return parsed rendering. Never uses attempts."""
        self.s.goto(url)
        self.fill(answers)
        page = self.s.page
        page.click(S.PREVIEW_BTN)
        page.wait_for_load_state()
        return S.parse_attempt_results(page.content())
