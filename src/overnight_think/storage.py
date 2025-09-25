"""Persistence utilities for run data and artifacts."""

from __future__ import annotations

import json
from pathlib import Path
from datetime import datetime
from typing import Generator, Iterable

from .models import MorningDigest, NodeRecord


class RunStorage:
    """Handles JSONL persistence for a single problem run."""

    def __init__(self, root: Path, problem_id: str) -> None:
        self.problem_id = problem_id
        self.run_dir = root / problem_id
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.nodes_path = self.run_dir / "nodes.jsonl"
        self.digest_path = self.run_dir / "morning_digest.json"

    def append_node(self, record: NodeRecord) -> None:
        with self.nodes_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record.to_dict()))
            handle.write("\n")

    def iter_nodes(self) -> Iterable[NodeRecord]:
        from .models import Role, JudgeScore, ValidatorResult, CostSnapshot, BudgetUsage  # avoid circular

        if not self.nodes_path.exists():
            return ()

        def _iter() -> Generator[NodeRecord, None, None]:
            with self.nodes_path.open("r", encoding="utf-8") as handle:
                for line in handle:
                    payload = json.loads(line)
                    validator = None
                    if payload.get("validator"):
                        v = payload["validator"]
                        validator = ValidatorResult(
                            name=v["name"],
                            score=v["score"],
                            passed=v["passed"],
                            details=v.get("details", {}),
                        )
                    judge = None
                    if payload.get("judge_score"):
                        j = payload["judge_score"]
                        judge = JudgeScore(
                            novelty_delta=j["novelty_delta"],
                            validator_delta=j["validator_delta"],
                            entropy_delta=j["entropy_delta"],
                            token_cost_delta=j["token_cost_delta"],
                        )
                    budget_snapshot = None
                    if payload.get("budget_snapshot"):
                        b = payload["budget_snapshot"]
                        budget_snapshot = BudgetUsage(
                            tokens_in=b["tokens_in"],
                            tokens_out=b["tokens_out"],
                            seconds=b["seconds"],
                            parallel_branches=b.get("parallel_branches", 0),
                        )
                    cost = payload.get("cost", {})
                    node = NodeRecord(
                        branch_id=payload["branch_id"],
                        parent_id=payload.get("parent_id"),
                        role=Role(payload["role"]),
                        model=payload["model"],
                        seed=payload.get("seed"),
                        temperature=payload.get("temperature"),
                        top_p=payload.get("top_p"),
                        prompt_hash=payload["prompt_hash"],
                        output_ref=payload.get("output_ref"),
                        validator=validator,
                        judge_score=judge,
                        cost=CostSnapshot(
                            tokens_in=cost.get("tokens_in", 0),
                            tokens_out=cost.get("tokens_out", 0),
                            seconds=cost.get("seconds", 0.0),
                        ),
                        metadata=payload.get("metadata", {}),
                    )
                    node.timestamp = datetime.fromisoformat(payload["timestamp"])
                    node.budget_snapshot = budget_snapshot
                    yield node
        return _iter()

    def write_digest(self, digest: MorningDigest) -> None:
        with self.digest_path.open("w", encoding="utf-8") as handle:
            json.dump(digest.to_dict(), handle, indent=2)

    def save_text_artifact(self, branch_id: str, filename: str, content: str) -> str:
        branch_dir = self.run_dir / "artifacts" / branch_id
        branch_dir.mkdir(parents=True, exist_ok=True)
        artifact_path = branch_dir / filename
        artifact_path.write_text(content, encoding="utf-8")
        return str(artifact_path.relative_to(self.run_dir))
