"""Fake WeBWorK site for --simulate and tests (Playwright route mocking; no network)."""
from __future__ import annotations
import re
import secrets
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from ..config import ROOT

FIX = ROOT / "fixtures" / "site"
SIM_BASE = "https://webwork.sim.test/webwork2/NYBpc"
SIM_USER, SIM_PASS = "simuser", "simpass-not-real"
PROBLEMS = {  # n -> (used, remaining text, score)
    "1": (0, "You have unlimited attempts remaining.", 0),
    "2": (1, "You have 0 attempts remaining.", 0),
    "3": (1, "You have 2 attempts remaining.", 50),
}


def _read(name: str) -> str:
    return (FIX / name).read_text()


class FakeSite:
    def __init__(self, allow_submit: bool = False):
        self.allow_submit = allow_submit
        self.state: dict[str, list] = {}
        self.submits = 0
        self.tokens: set[str] = set()
        self.logins = 0
        self.violations: list[str] = []
        self.previews = 0

    def expire_sessions(self) -> None:
        self.tokens.clear()

    def _logged(self, req) -> bool:
        m = re.search(r"simsess=([^;]+)", req.headers.get("cookie", ""))
        return bool(m and m.group(1) in self.tokens)

    def handle(self, route) -> None:
        req = route.request
        path = urlparse(req.url).path.rstrip("/")
        base = urlparse(SIM_BASE).path
        body = req.post_data or ""
        headers = {"content-type": "text/html"}
        is_submit = "submitAnswers" in body
        if "checkAnswers" in body or (is_submit and not self.allow_submit):
            self.violations.append(body[:80])
            return route.fulfill(status=403, body="forbidden", headers=headers)
        rel = path[len(base):].strip("/") if path.startswith(base) else None
        if rel is None:
            return route.fulfill(status=404, body="nf", headers=headers)
        if req.method == "POST" and rel == "" and "passwd" in body:
            q = parse_qs(body)
            if q.get("user") == [SIM_USER] and q.get("passwd") == [SIM_PASS]:
                tok = secrets.token_hex(8)
                self.tokens.add(tok)
                self.logins += 1
                headers["set-cookie"] = f"simsess={tok}; Path=/"
                return route.fulfill(status=200, body=_read("sets.html"), headers=headers)
            return route.fulfill(status=200, body=_read("login.html").replace("<!--ERR-->", "<p class='alert-danger'>Your authentication failed.</p>"), headers=headers)
        if not self._logged(req):
            return route.fulfill(status=200, body=_read("login.html"), headers=headers)
        if rel == "":
            return route.fulfill(status=200, body=_read("sets.html"), headers=headers)
        parts = rel.split("/")
        if len(parts) == 1:
            return route.fulfill(status=200, body=_read("set_open.html"), headers=headers)
        n = parts[1]
        used, rem, score = self.state.get(n) or PROBLEMS.get(n, PROBLEMS["1"])
        if req.method == "POST" and is_submit:
            self.submits += 1
            ok = parse_qs(body).get("AnSwEr0001", [""])[0] == "12"
            used += 1
            score = 100 if ok else score
            rem = "You have unlimited attempts remaining." if "unlimited" in rem else rem
            self.state[n] = (used, rem, score)
        html = (_read("problem.html").replace("<!--USED-->", str(used)).replace("<!--REMAINING-->", rem)
                .replace("<!--SCORE-->", str(score)).replace("<!--A-->", "").replace("<!--V1-->", "").replace("<!--V2-->", ""))
        if req.method == "POST" and "previewAnswers" in body:
            self.previews += 1
            q = parse_qs(body)
            e1, e2 = q.get("AnSwEr0001", [""])[0], q.get("AnSwEr0002", [""])[0]
            res = (_read("results.html").replace("<!--E1-->", e1).replace("<!--E2-->", e2)
                   .replace("<!--P1-->", e1).replace("<!--P2-->", e2.replace("^", "<sup>") if False else e2))
            html = html.replace("<!--RESULTS-->", res)
        return route.fulfill(status=200, body=html, headers=headers)
