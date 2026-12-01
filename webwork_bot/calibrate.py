"""--calibrate: READ-ONLY crawl of closed sets to learn answer formats.
GET only. No Preview, no Submit, no Check. Accepted answers shown in closed-set inputs
are stored as format examples (never as answers to future randomized questions)."""
from __future__ import annotations
import json
import logging
import re
from pathlib import Path

log = logging.getLogger("calibrate")

# Heuristic format tags from an accepted answer string.
_TAGS = [
    ("sqrt", r"sqrt\("), ("exp/ln", r"\b(ln|log|exp|e\^)"), ("trig", r"\b(sin|cos|tan|sec|csc|cot)"),
    ("fraction", r"/"), ("power", r"\^"), ("interval", r"^[\[(].*,.*[\])]$"),
    ("list", r","), ("infinity", r"\b(inf|infinity)\b"), ("constant C", r"\bC\b"),
    ("number", r"^-?\d+(\.\d+)?$"),
]


def tags(ans: str) -> list[str]:
    return [t for t, rx in _TAGS if re.search(rx, ans)]


def calibrate(nav, db, out_dir: Path, max_sets: int = 10, max_problems: int = 30) -> dict:
    examples = []
    sets = nav.past_assignments()[:max_sets]
    n = 0
    for st in sets:
        for pr in nav.open_assignment(st["url"]):
            if n >= max_problems:
                break
            p = nav.read_problem(pr["url"])
            n += 1
            for f in p["fields"]:
                ans = p["previous_answers"].get(f["name"], "")
                if not ans or p["score_pct"] < 100:
                    continue  # only accepted (100%) answers are trustworthy format examples
                ex = {"set": st["name"], "url": pr["url"], "field_type": f["type"],
                      "question": p["question_text"][:300], "accepted": ans, "tags": tags(ans)}
                examples.append(ex)
                db.set_note(f"example:{st['name']}:{pr['url'].rstrip('/').split('/')[-1]}:{f['name']}", json.dumps(ex))
    summary = {}
    for ex in examples:
        for t in ex["tags"] or ["plain"]:
            summary.setdefault(t, []).append(ex["accepted"])
    out_dir.mkdir(parents=True, exist_ok=True)
    md = ["# Answer formats learned from past assignments (read-only)", "",
          f"{len(examples)} accepted answers from {len(sets)} closed sets.", ""]
    for t, vals in sorted(summary.items()):
        md.append(f"## {t}")
        md += [f"- `{v}`" for v in dict.fromkeys(vals)][:8]
        md.append("")
    (out_dir / "ANSWER_FORMATS.md").write_text("\n".join(md))
    db.set_note("summary", json.dumps({t: list(dict.fromkeys(v))[:8] for t, v in summary.items()}))
    log.info("calibrated: %d examples", len(examples))
    return {"sets": len(sets), "examples": len(examples), "tags": sorted(summary)}
