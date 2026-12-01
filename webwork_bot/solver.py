from __future__ import annotations
from typing import Protocol


class Solver(Protocol):
    def solve(self, question: dict, angle: int = 0, feedback: str = "") -> dict | None: ...


class NoOpSolver:
    """M1: no model API. Returns None (= 'no answer')."""
    def solve(self, question: dict, angle: int = 0, feedback: str = "") -> dict | None:
        return None


def make_solver(cfg, db):
    """Real model solver if secrets/anthropic_key exists, else NoOp."""
    from .telegram import _secret
    key = _secret("anthropic_key")
    if not key:
        return NoOpSolver()
    import json
    from .llm import AnthropicSolver
    fmt = db.notes().get("summary", "")
    fmt_s = "\n".join(f"{k}: {', '.join(v[:3])}" for k, v in json.loads(fmt).items()) if fmt else ""
    return AnthropicSolver(key, cfg.models, fmt_s)
