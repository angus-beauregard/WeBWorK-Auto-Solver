from __future__ import annotations
from typing import Protocol


class Solver(Protocol):
    def solve(self, question: dict, angle: int = 0, feedback: str = "") -> dict | None: ...


class NoOpSolver:
    """M1: no model API. Returns None (= 'no answer')."""
    def solve(self, question: dict, angle: int = 0, feedback: str = "") -> dict | None:
        return None


def make_solver(cfg, db):
    """The default solver runs locally and makes no model API calls."""
    from .local_math import LocalMathSolver

    return LocalMathSolver()
