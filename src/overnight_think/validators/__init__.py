"""Validator suite exports."""

from __future__ import annotations

from pathlib import Path
from typing import List

from ..models import ProblemSpec, ProblemType
from .base import BaseValidator, ValidatorSuite
from .code import CodeValidator
from .optimization import OptimizationValidator
from .planning import PlanningValidator


def build_validator_suite(problem: ProblemSpec, project_root: Path) -> ValidatorSuite:
    validators: List[BaseValidator] = []
    if problem.task_type == ProblemType.CODE:
        validators.append(CodeValidator(project_root=project_root))
    if problem.task_type == ProblemType.OPTIMIZATION:
        validators.append(OptimizationValidator())
    if problem.task_type in {ProblemType.PLANNING, ProblemType.RESEARCH}:
        validators.append(PlanningValidator())
    return ValidatorSuite(validators)


__all__ = [
    "ValidatorSuite",
    "build_validator_suite",
    "CodeValidator",
    "OptimizationValidator",
    "PlanningValidator",
]
