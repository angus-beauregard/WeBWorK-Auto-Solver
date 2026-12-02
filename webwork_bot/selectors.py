"""ALL WeBWorK DOM selectors and parsers live here (single fix point for layout changes)."""
from __future__ import annotations
import re
from datetime import datetime
from urllib.parse import urljoin
from bs4 import BeautifulSoup

# --- selectors -------------------------------------------------------------
LOGIN_USER = 'input[name="user"]'
LOGIN_PASS = 'input[name="passwd"]'
LOGIN_BTN = 'form#login_form input[type="submit"]'
PREVIEW_BTN = 'input[name="previewAnswers"]'
PROBLEM_FORM = "#problemMainForm"
ANSWER_NAME_RE = re.compile(r"^(?:AnSwEr\d+|MuLtIaNsWeR(?:\d+|_AnSwEr\d+_\d+))$", re.I)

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
    t = text.strip().lower()
    if t.startswith("closed") or "was due" in t:
        return "closed"
    if t.startswith("open") or "now open" in t:
        return "open"
    if "will open" in t or t.startswith("opens"):
        return "upcoming"
    return "unknown"


def parse_sets(html: str, page_url: str) -> list[dict]:
    out = []
    for tr in soup(html).select("tr"):
        a = tr.select_one("a.set-id-tooltip") or tr.select_one("a[href]")
        tds = tr.select("td")
        if not a or len(tds) < 2 or "logout" in a["href"].lower() or "hardcopy" in a["href"].lower():
            continue
        status_text = tds[1].get_text(" ", strip=True)
        m = DUE_RE.search(status_text)
        out.append({
            "name": a.get_text(strip=True),
            "url": urljoin(page_url, a["href"]).split("?")[0],
            "status": classify_status(status_text),
            "status_text": status_text,
            "due_raw": m.group(0) if m else None,
            "due_iso": parse_due(status_text),
            "answers_available": "answers" in status_text.lower() and "available" in status_text.lower(),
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


def mathml_to_text(el) -> str:
    """Linearise MathML (from MathJax assistive layer) into plain text like (a)/(b), x^(2), sqrt(x)."""
    from bs4 import NavigableString
    if isinstance(el, NavigableString):
        return str(el)
    n = el.name
    kids = [c for c in el.children if getattr(c, "name", None) or str(c).strip()]
    t = [mathml_to_text(c) for c in kids]
    if n in ("mspace", "mstyle") and not t:
        return ""
    if n == "mfrac" and len(t) == 2:
        return f"({t[0]})/({t[1]})"
    if n == "msup" and len(t) == 2:
        return f"{t[0]}^({t[1]})"
    if n in ("msub", "munder") and len(t) == 2:
        return f"{t[0]}_({t[1]})"
    if n in ("msubsup", "munderover") and len(t) == 3:
        return f"{t[0]}_({t[1]})^({t[2]})"
    if n == "msqrt":
        return f"sqrt({''.join(t)})"
    if n == "mroot" and len(t) == 2:
        return f"root({t[1]}, {t[0]})"
    if n == "mtr":
        return " | ".join(x.strip() for x in t if x.strip())
    if n == "mtable":
        return "; ".join(x.strip() for x in t if x.strip())
    if n == "mo":
        return f" {''.join(t)} " if ''.join(t).strip() in "=+−-<>≤≥≠±" and ''.join(t).strip() else "".join(t)
    return "".join(t)


def problem_content(body) -> tuple[str, list[str]]:
    import copy
    b = copy.copy(body)
    for x in b.select(".mq-editable-field, .knowl-output, a.knowl"):
        x.decompose()
    expressions = []
    for c in b.select("mjx-container"):
        mm = c.select_one("math")
        value = mathml_to_text(mm).replace("−", "-").strip() if mm else ""
        if value:
            expressions.append(value)
        c.replace_with(" " + value + " ")
    for x in b.select("script, style, svg, input, select, textarea"):
        x.decompose()
    return re.sub(r"\s+", " ", b.get_text(" ", strip=True)).strip(), expressions


def parse_problem(html: str) -> dict:
    s = soup(html)
    page = s.get_text(" ", strip=True)
    summary = s.select_one("#score_summary") or s.select_one("#output_summary")
    status = summary.get_text(" ", strip=True) if summary else ""
    unlimited = bool(re.search(r"\bYou have unlimited attempts remaining\.", status, re.I))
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
    closed = "set is closed" in page.lower()
    score = int(m.group(1)) if m else 0

    body = s.select_one("#problem_body, .problem-content") or s
    text, expressions = problem_content(body)
    fields: dict[str, dict] = {}
    for el in (s.select_one(PROBLEM_FORM) or s).select("input, select, textarea"):
        name = el.get("name", "")
        if not ANSWER_NAME_RE.match(name):
            continue
        kind = el.name if el.name != "input" else (el.get("type") or "text").lower()
        f = fields.setdefault(name, {"name": name, "kind": "select" if kind == "select" else kind, "options": []})
        if kind in ("radio", "checkbox"):
            f["options"].append(el.get("value", ""))
            label = el.find_parent("label")
            if label is not None:
                f.setdefault("option_labels", {})[el.get("value", "")] = problem_content(label)[0]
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
        "unlimited_attempts": unlimited and remaining is None,
        "question_text": text, "math": expressions,
        "graph_sources": [el["src"] for el in body.select("img.image-view-elt[src]")
                          if el.find_parent(class_="knowl-output") is None],
        "fields": list(fields.values()),
        "has_preview": s.select_one(PREVIEW_BTN) is not None,
        "set_closed": closed,
        "previous_answers": {f["name"]: f.get("value", "") for f in fields.values() if f.get("value")},
    }


def parse_attempt_results(html: str) -> list[dict]:
    """Real layout (verified): header row of <th> (Entered, Answer Preview[, Result, Messages]),
    one data row per answer. Also accepts the transposed layout (label in first column)."""
    s = soup(html)
    table = s.select_one("table.attemptResults")
    if not table:
        return []
    rows = table.select("tr")
    if not rows:
        return []

    def cell_text(c):
        if c.select_one("math"):
            return mathml_to_text(c.select_one("math"))
        return c.get_text(" ", strip=True)

    def norm(label):
        l = label.lower()
        return {"answer preview": "preview", "messages": "message", "message": "message"}.get(l, l)

    first = rows[0].select("th, td")
    if first and all(c.name == "th" for c in first) and len(rows) > 1:
        heads = [norm(c.get_text(" ", strip=True)) for c in first]
        out = []
        for n, tr in enumerate(rows[1:], 1):
            cells = tr.select("td")
            if not cells:
                continue
            d = {"index": n, "entered": "", "preview": "", "result": "", "message": ""}
            for h, c in zip(heads, cells):
                d[h] = cell_text(c)
            out.append(d)
        return out
    data = {}
    ncols = 0
    for tr in rows:
        cells = tr.select("th, td")
        if cells:
            data[norm(cells[0].get_text(" ", strip=True))] = [cell_text(c) for c in cells[1:]]
            ncols = max(ncols, len(cells) - 1)
    out = []
    for i in range(ncols):
        g = lambda k: data.get(k, [])[i] if i < len(data.get(k, [])) else ""
        out.append({"index": i + 1, "entered": g("entered"), "preview": g("preview"),
                    "result": g("result"), "message": g("message")})
    return out
