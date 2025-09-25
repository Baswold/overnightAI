"""Optimization validator that tracks objective improvements."""

from __future__ import annotations

import re
from typing import Dict, Tuple

from ..branch import BranchState
from ..models import ProblemSpec, ValidatorResult
from .base import BaseValidator


class OptimizationValidator(BaseValidator):
    name = "optimization"

    def __init__(self, mode: str = "min") -> None:
        if mode not in {"min", "max"}:
            raise ValueError("mode must be 'min' or 'max'")
        self.mode = mode
        self.best_per_branch: Dict[Tuple[str, str], float] = {}

    def run(
        self,
        problem: ProblemSpec,
        branch: BranchState,
        proposal: str,
        critique: str,
        cycle: int,
    ) -> ValidatorResult:
        values = [float(match) for match in re.findall(r"objective\s*=\s*(-?\d+\.?\d*)", proposal)]
        if not values:
            return ValidatorResult(
                name=self.name,
                score=0.0,
                passed=False,
                details={"error": "No objective scores found in proposal"},
            )
        candidate = min(values) if self.mode == "min" else max(values)
        key = (problem.problem_id, branch.branch_id)
        previous = self.best_per_branch.get(key)
        if previous is None:
            improvement = 0.0
            self.best_per_branch[key] = candidate
        else:
            if self.mode == "min":
                improvement = previous - candidate
                self.best_per_branch[key] = min(previous, candidate)
            else:
                improvement = candidate - previous
                self.best_per_branch[key] = max(previous, candidate)
        score = max(0.0, min(1.0, abs(improvement)))
        passed = previous is not None and improvement >= 0
        details = {
            "best_objective": self.best_per_branch[key],
            "recent_improvement": improvement,
            "mode": self.mode,
            "values_found": values,
        }
        return ValidatorResult(
            name=self.name,
            score=score,
            passed=passed,
            details=details,
        )
