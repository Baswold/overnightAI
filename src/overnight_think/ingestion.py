"""Problem ingestion helpers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from .models import ProblemSpec, ProblemType, RiskLevel


def load_problem(path: Path) -> ProblemSpec:
    data: Dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return ProblemSpec(
        problem_id=data["problem_id"],
        title=data.get("title", data["problem_id"]),
        description=data.get("description", ""),
        task_type=ProblemType(data.get("task_type", "code")),
        risk_level=RiskLevel(data.get("risk_level", "low")),
        metadata=data.get("metadata", {}),
    )
