"""Anthropic Messages API solver (stdlib HTTP). Needs secrets/anthropic_key; absent -> NoOp via factory."""
from __future__ import annotations
import json
import re
from .net import post_json
from .redact import register_secret

PRICES = {"haiku": (1.0, 5.0), "sonnet": (3.0, 15.0)}  # USD per 1M tokens (in, out); config-overridable
SYSTEM = ("You solve one WeBWorK question using the exact randomized values shown. Reply with ONLY a JSON object: "
          '{"answers": {"<field name>": "<answer string>"}, "confidence": <0..1>}. '
          "Use WeBWorK syntax: sqrt(x), x^2, ln(x), e^x, pi, (a)/(b); add +C for indefinite integrals; "
          "intervals like (1,inf). No prose.")


def cost(model: str, tin: int, tout: int, prices=PRICES) -> float:
    key = "haiku" if "haiku" in model else "sonnet"
    pi, po = prices[key]
    return (tin * pi + tout * po) / 1e6


class AnthropicSolver:
    def __init__(self, api_key: str, models: dict, format_summary: str = "", post=post_json):
        register_secret(api_key)
        self.key, self.models, self.fmt, self.post = api_key, models, format_summary, post

    def solve(self, q: dict, angle: int = 0, feedback: str = "") -> dict | None:
        model = self.models["cheap"] if angle == 0 and (q.get("attempts_remaining") is None or q["attempts_remaining"] > 2) else self.models["strong"]
        user = f"Question:\n{q['question_text']}\n\nFields: {json.dumps([(f['name'], f['type']) for f in q['fields']])}\n"
        if self.fmt:
            user += f"\nFormat examples from past accepted answers:\n{self.fmt}\n"
        if angle:
            user += f"\nPrevious attempt failed ({feedback or 'wrong'}). Try a different approach/interpretation (angle {angle})."
        r = self.post("https://api.anthropic.com/v1/messages",
                      {"model": model, "max_tokens": 1500, "system": SYSTEM, "messages": [{"role": "user", "content": user}]},
                      {"x-api-key": self.key, "anthropic-version": "2023-06-01"})
        text = "".join(b.get("text", "") for b in r.get("content", []))
        m = re.search(r"\{.*\}", text, re.S)
        u = r.get("usage", {})
        usd = cost(model, u.get("input_tokens", 0), u.get("output_tokens", 0))
        tokens = u.get("input_tokens", 0) + u.get("output_tokens", 0)
        try:
            d = json.loads(m.group(0))
            return {"answers": {k: str(v) for k, v in d["answers"].items()}, "confidence": float(d.get("confidence", 0.5)),
                    "usd": usd, "tokens": tokens, "model": model}
        except Exception:
            return {"answers": {}, "confidence": 0.0, "usd": usd, "tokens": tokens, "model": model}
