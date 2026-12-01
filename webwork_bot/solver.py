from __future__ import annotations
from typing import Protocol


class Solver(Protocol):
    def solve(self, question: dict) -> dict | None: ...


class NoOpSolver:
    """M1: no model API. Returns None (= 'no answer')."""
    def solve(self, question: dict) -> dict | None:
        return None
