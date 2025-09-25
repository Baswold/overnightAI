"""Validator base classes and suite orchestration."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List, Optional, Sequence

from ..branch import BranchState
from ..models import ProblemSpec, ValidatorResult


class BaseValidator(ABC):
    name: str

    @abstractmethod
    def run(
        self,
        problem: ProblemSpec,
        branch: BranchState,
        proposal: str,
        critique: str,
        cycle: int,
    ) -> Optional[ValidatorResult]:
        """Execute validator and return result if applicable."""


class ValidatorSuite:
    """Aggregates multiple validators and returns consolidated results."""

    def __init__(self, validators: Sequence[BaseValidator]) -> None:
        self.validators = list(validators)

    def run(
        self,
        problem: ProblemSpec,
        branch: BranchState,
        proposal: str,
        critique: str,
        cycle: int,
    ) -> Optional[ValidatorResult]:
        results: List[ValidatorResult] = []
        for validator in self.validators:
            result = validator.run(problem, branch, proposal, critique, cycle)
            if result:
                results.append(result)
        if not results:
            return None
        if len(results) == 1:
            return results[0]
        overall_passed = all(result.passed for result in results)
        average_score = sum(result.score for result in results) / len(results)
        details = {
            "individual": [result.to_dict() for result in results],
            "count": len(results),
        }
        return ValidatorResult(
            name="suite",
            score=average_score,
            passed=overall_passed,
            details=details,
        )
