"""ALL WeBWorK DOM selectors and parsers live here (single fix point for layout changes)."""
from __future__ import annotations
import re
from datetime import datetime
from urllib.parse import urljoin
from bs4 import BeautifulSoup

# --- selectors -------------------------------------------------------------
LOGIN_USER = 'input[name="user"]'
LOGIN_PASS = 'input[name="passwd"]'
LOGIN_BTN = 'input[name="login"]'
PREVIEW_BTN = 'input[name="previewAnswers"]'
PROBLEM_FORM = "#problemMainForm"
ANSWER_NAME_RE = re.compile(r"^(AnSwEr\d+|MuLtIaNsWeR\d+)", re.I)

DUE_RE = re.compile(r"(\d{1,2}/\d{1,2}/\d{4})\s+at\s+(\d{1,2}:\d{2}\s*[ap]m)", re.I)


def soup(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "lxml")


def is_login_page(html: str) -> bool:
    return soup(html).select_one(LOGIN_PASS) is not None


def login_error(html: str) -> str | None:
    t = soup(html).get_text(" ", strip=True).lower()
    for m in ("authentication failed", "login failed", "incorrect", "invalid"):
        if m in t:
            return m
    return None


def parse_due(text: str) -> str | None:
    m = DUE_RE.search(text)
    if not m:
        return None
    try:
        dt = datetime.strptime(f"{m.group(1)} {m.group(2).replace(' ', '').upper()}", "%m/%d/%Y %I:%M%p")
    except ValueError:
        return None
    return dt.isoformat()


def classify_status(text: str) -> str:
    t = text.lower()
    if "will open" in t:
        return "upcoming"
    if "closed" in t:
        return "closed"
    if "open" in t or "due" in t:
        return "open"
    return "unknown"


def parse_sets(html: str, page_url: str) -> list[dict]:
    out = []
    for tr in soup(html).select("tr"):
        a = tr.select_one("a[href]")
        if not a or "logout" in a["href"].lower():
            continue
        status_text = tr.select("td")[-1].get_text(" ", strip=True) if tr.select("td") else ""
        out.append({
            "name": a.get_text(strip=True),
            "url": urljoin(page_url, a["href"]).split("?")[0],
            "status": classify_status(status_text),
            "status_text": status_text,
            "due_raw": (DUE_RE.search(status_text).group(0) if DUE_RE.search(status_text) else None),
            "due_iso": parse_due(status_text),
        })
    return out


def _int(s: str):
    m = re.search(r"\d+", s)
    return int(m.group()) if m else None


def parse_problem_list(html: str, page_url: str) -> list[dict]:
    s = soup(html)
    out = []
    for table in s.select("table"):
        heads = [th.get_text(strip=True).lower() for th in table.select("th")]
        if "attempts" not in heads and "remaining" not in heads:
            continue
        for tr in table.select("tbody tr") or table.select("tr"):
            tds = tr.select("td")
            a = tr.select_one("a[href]")
            if not a or len(tds) != len(heads):
                continue
            row = dict(zip(heads, [td.get_text(" ", strip=True) for td in tds]))
            rem = row.get("remaining", "")
            out.append({
                "name": a.get_text(strip=True),
                "url": urljoin(page_url, a["href"]).split("?")[0],
                "attempts_used": _int(row.get("attempts", "")),
                "attempts_remaining": None if "unlimited" in rem.lower() or not rem else _int(rem),
                "score_pct": _int(row.get("status", "")),
            })
    return out


def guess_type(text: str, field_kind: str) -> str:
    if field_kind in ("radio", "select"):
        return "mc"
    if field_kind == "checkbox":
        return "mc_multi"
    t = text.lower()
    if re.search(r"formula|expression|function of", t):
        return "formula"
    if re.search(r"number|decimal|numeric|value", t):
        return "numeric"
    return "text"


def parse_problem(html: str) -> dict:
    s = soup(html)
    page = s.get_text(" ", strip=True)
    m = re.search(r"attempted this problem\s+(\d+)\s+time", page)
    used = int(m.group(1)) if m else 0
    m = re.search(r"(\d+)\s+attempts?\s+remaining", page)
    if m:
        remaining = int(m.group(1))
    elif re.search(r"unlimited attempts", page, re.I):
        remaining = None
    else:
        remaining = None
    m = re.search(r"recorded score is\s+(\d+)\s*%", page)
    score = int(m.group(1)) if m else 0

    body = s.select_one("#problem_body, .problem-content") or s
    fields: dict[str, dict] = {}
    for el in (s.select_one(PROBLEM_FORM) or s).select("input, select, textarea"):
        name = el.get("name", "")
        if not ANSWER_NAME_RE.match(name):
            continue
        kind = el.name if el.name != "input" else (el.get("type") or "text").lower()
        f = fields.setdefault(name, {"name": name, "kind": "select" if kind == "select" else kind, "options": []})
        if kind in ("radio", "checkbox"):
            f["options"].append(el.get("value", ""))
        elif kind == "select":
            f["options"] = [o.get("value", o.get_text(strip=True)) for o in el.select("option")]
        else:
            f["value"] = el.get("value", "")
    # per-field context text for type guessing
    for name, f in fields.items():
        el = (s.select_one(PROBLEM_FORM) or s).find(attrs={"name": name})
        ctx = ""
        if el is not None:
            par = el.find_parent("p") or el.parent
            ctx = par.get_text(" ", strip=True) if par else ""
        t = guess_type(ctx, f["kind"])
        if t == "text":
            t = guess_type(body.get_text(" ", strip=True), f["kind"]) if len(fields) == 1 else t
        f["type"] = t
    return {
        "attempts_used": used, "attempts_remaining": remaining, "score_pct": score,
        "question_text": body.get_text(" ", strip=True),
        "fields": list(fields.values()),
        "has_preview": s.select_one(PREVIEW_BTN) is not None,
    }


def parse_attempt_results(html: str) -> list[dict]:
    """Transposed WW table: first column = row label, one column per answer."""
    s = soup(html)
    table = s.select_one("table.attemptResults")
    if not table:
        return []
    rows = {}
    ncols = 0
    for tr in table.select("tr"):
        cells = [c.get_text(" ", strip=True) for c in tr.select("th, td")]
        if not cells:
            continue
        label = cells[0].lower()
        if label:
            rows[label] = cells[1:]
            ncols = max(ncols, len(cells) - 1)
    res = []
    for i in range(ncols):
        g = lambda k: (rows.get(k) or [""] * ncols)[i] if i < len(rows.get(k) or []) else ""
        res.append({"index": i + 1, "entered": g("entered"), "preview": g("answer preview"),
                    "result": g("result"), "message": g("messages")})
    return res
