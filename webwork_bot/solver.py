from __future__ import annotations
from typing import Protocol


class Solver(Protocol):
    def solve(self, question: dict, angle: int = 0, feedback: str = "") -> dict | None: ...


class NoOpSolver:
    """M1: no model API. Returns None (= 'no answer')."""
    def solve(self, question: dict, angle: int = 0, feedback: str = "") -> dict | None:
        return None


class LazySolver:
    """Defers importing sympy and the math modules until a question is actually solved."""
    def __init__(self):
        self._solver = None

    def solve(self, question: dict, angle: int = 0, feedback: str = "") -> dict | None:
        if self._solver is None:
            from .local_math import LocalMathSolver
            self._solver = LocalMathSolver()
        return self._solver.solve(question, angle=angle, feedback=feedback)


def make_solver(cfg, db):
    """The default solver runs locally and makes no model API calls."""
    return LazySolver()
