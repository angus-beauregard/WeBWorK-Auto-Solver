"""Read-only navigation tools. No Submit/Check code path exists here by design."""
from __future__ import annotations
from urllib.parse import urljoin, urlsplit

from playwright.sync_api import Error as PlaywrightError

from . import selectors as S
from .graph_math import graph_count

Answer = str | list[str]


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
        sources = p["graph_sources"]
        if sources and graph_count(p["question_text"]) == len(sources):
            images = []
            host = urlsplit(self.base).netloc
            for source in sources:
                image_url = urljoin(url, source)
                target = urlsplit(image_url)
                if (target.scheme != "https" or target.netloc != host
                        or not target.path.startswith("/webwork2_files/")):
                    break
                try:
                    response = self.s.ctx.request.get(image_url, max_redirects=0, timeout=5000)
                    if not response.ok:
                        break
                    image = response.body()
                    if len(image) > 2_000_000:
                        break
                    images.append(image)
                except (PlaywrightError, OSError):
                    break
            if len(images) == len(sources):
                p["graph_images"] = images
        return p

    def past_assignments(self) -> list[dict]:
        return [a for a in self.list_assignments() if a["status"] == "closed"]

    def fill(self, answers: dict[str, Answer]) -> None:
        """Validate all entries, then set and verify the live form controls."""
        if any(not S.ANSWER_NAME_RE.fullmatch(name) for name in answers):
            raise ValueError("unrecognized answer field name")
        self.s.page.evaluate("""([selector, answers]) => {
            const form = document.querySelector(selector);
            if (!form) throw new Error('answer form missing');
            const controls = Array.from(form.elements);
            const entries = Object.entries(answers).map(([name, answer]) => {
                const group = controls.filter(el => el.name === name);
                const kind = group[0]?.type;
                if (!kind || group.some(el => el.type !== kind || el.disabled)) {
                    throw new Error('missing or disabled answer field: ' + name);
                }
                const isChoice = kind === 'radio' || kind === 'checkbox';
                const values = Array.isArray(answer) ? answer : [answer];
                if (values.some(value => typeof value !== 'string')
                    || new Set(values).size !== values.length
                    || (kind !== 'checkbox' && (values.length !== 1 || Array.isArray(answer)))) {
                    throw new Error('invalid answer shape: ' + name);
                }
                if (isChoice && values.some(value => !group.some(el => el.value === value))) {
                    throw new Error('invalid answer option: ' + name);
                }
                if (kind === 'select-one' && !Array.from(group[0].options).some(
                    opt => opt.value === values[0] && !opt.disabled && !opt.closest('optgroup[disabled]')
                )) throw new Error('invalid answer option: ' + name);
                if (!isChoice && (group.length !== 1 || ![
                    'select-one', 'text', 'hidden', 'number', 'textarea'
                ].includes(kind))) throw new Error('unsupported answer control: ' + name);
                return {name, group, kind, values, isChoice};
            });
            for (const {group, kind, values, isChoice} of entries) {
                if (isChoice) {
                    for (const el of group) {
                        const checked = values.includes(el.value);
                        if ((kind === 'checkbox' || checked) && el.checked !== checked) el.click();
                    }
                    if (group.some(el => el.checked !== values.includes(el.value))) {
                        throw new Error('answer selection did not persist: ' + group[0].name);
                    }
                } else {
                    const el = group[0];
                    el.value = values[0];
                    el.dispatchEvent(new Event('input', {bubbles: true}));
                    el.dispatchEvent(new Event('change', {bubbles: true}));
                    if (el.value !== values[0]) throw new Error('answer value did not persist: ' + el.name);
                }
            }
            const submitted = new FormData(form);
            for (const {name, values} of entries) {
                const actual = submitted.getAll(name);
                if (actual.length !== values.length || values.some(value => !actual.includes(value))) {
                    throw new Error('answer would serialize incorrectly: ' + name);
                }
            }
        }""", [S.PROBLEM_FORM, answers])

    def preview(self, url: str, answers: dict[str, Answer]) -> list[dict]:
        """Fill text fields, click Preview, return parsed rendering. Never uses attempts."""
        self.s.goto(url)
        self.fill(answers)
        page = self.s.page
        page.click(S.PREVIEW_BTN)
        page.wait_for_load_state()
        return S.parse_attempt_results(page.content())
