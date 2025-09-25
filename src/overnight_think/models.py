"""Core data models for the overnight thinking system."""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional


class ProblemType(str, Enum):
    """Supported problem categories with predefined halting contracts."""

    CODE = "code"
    OPTIMIZATION = "optimization"
    PLANNING = "planning"
    RESEARCH = "research"


class RiskLevel(str, Enum):
    """Risk tags determine retrieval/tool policies."""

    LOW = "low"
    HIGH = "high"
    RESTRICTED = "restricted"


class Role(str, Enum):
    """Agent roles participating in the reasoning loop."""

    THINKER = "Thinker"
    CYNIC = "Cynic"
    JUDGE = "Judge"


class BranchAction(str, Enum):
    """Judge-directed actions that control the search tree."""

    CONTINUE = "CONTINUE"
    PIVOT = "PIVOT"
    PRUNE = "PRUNE"
    CONCLUDE = "CONCLUDE"


@dataclass
class BudgetConfig:
    """Static budget envelope for a problem run."""

    token_budget: int = 100_000
    wall_time_budget_seconds: int = 8 * 60 * 60
    max_parallel_branches: int = 4


@dataclass
class BudgetUsage:
    """Tracks actual resource consumption during a run."""

    tokens_in: int = 0
    tokens_out: int = 0
    seconds: float = 0.0
    parallel_branches: int = 0

    def total_tokens(self) -> int:
        return self.tokens_in + self.tokens_out

    def to_dict(self) -> Dict[str, Any]:
        return {
            "tokens_in": self.tokens_in,
            "tokens_out": self.tokens_out,
            "seconds": self.seconds,
            "parallel_branches": self.parallel_branches,
        }


@dataclass
class BudgetLedger:
    """Snapshot of the budget allocations enforced by the Judge."""

    config: BudgetConfig
    total_usage: BudgetUsage = field(default_factory=BudgetUsage)
    per_branch: Dict[str, BudgetUsage] = field(default_factory=dict)

    def envelope_for_branch(self, branch_id: str) -> BudgetUsage:
        if branch_id not in self.per_branch:
            self.per_branch[branch_id] = BudgetUsage()
        return self.per_branch[branch_id]

    def as_dict(self) -> Dict[str, Any]:
        return {
            "config": asdict(self.config),
            "total_usage": self.total_usage.to_dict(),
            "per_branch": {
                branch: usage.to_dict() for branch, usage in self.per_branch.items()
            },
        }


@dataclass
class JudgeScore:
    """Judge scoring tuple with explicit deltas."""

    novelty_delta: float
    validator_delta: float
    entropy_delta: float
    token_cost_delta: float

    def stagnant_metrics(self) -> int:
        return sum(
            1
            for metric, threshold in (
                (self.novelty_delta, 0.05),
                (self.validator_delta, 0.05),
                (self.entropy_delta, 0.05),
            )
            if metric < threshold
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "novelty_delta": self.novelty_delta,
            "validator_delta": self.validator_delta,
            "entropy_delta": self.entropy_delta,
            "token_cost_delta": self.token_cost_delta,
        }


@dataclass
class ValidatorResult:
    """Structured output from validators to inform Judge decisions."""

    name: str
    score: float
    passed: bool
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "score": self.score,
            "passed": self.passed,
            "details": self.details,
        }


@dataclass
class CostSnapshot:
    """Cost accounting for a single node."""

    tokens_in: int
    tokens_out: int
    seconds: float

    def to_dict(self) -> Dict[str, Any]:
        return {
            "tokens_in": self.tokens_in,
            "tokens_out": self.tokens_out,
            "seconds": self.seconds,
        }


@dataclass
class HaltingProof:
    """Evidence for why a run concluded."""

    reason: str
    thresholds_hit: Dict[str, Any]
    branch_ids: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "reason": self.reason,
            "thresholds_hit": self.thresholds_hit,
            "branch_ids": self.branch_ids,
        }


@dataclass
class NodeRecord:
    """Persisted representation of a reasoning step."""

    branch_id: str
    parent_id: Optional[str]
    role: Role
    model: str
    seed: Optional[int]
    temperature: Optional[float]
    top_p: Optional[float]
    prompt_hash: str
    output_ref: Optional[str]
    validator: Optional[ValidatorResult]
    judge_score: Optional[JudgeScore]
    cost: CostSnapshot
    budget_snapshot: Optional[BudgetUsage] = None
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        payload = {
            "branch_id": self.branch_id,
            "parent_id": self.parent_id,
            "role": self.role.value,
            "model": self.model,
            "seed": self.seed,
            "temperature": self.temperature,
            "top_p": self.top_p,
            "prompt_hash": self.prompt_hash,
            "output_ref": self.output_ref,
            "cost": self.cost.to_dict(),
            "timestamp": self.timestamp.isoformat(),
            "metadata": self.metadata,
        }
        if self.validator:
            payload["validator"] = self.validator.to_dict()
        if self.judge_score:
            payload["judge_score"] = self.judge_score.to_dict()
        if self.budget_snapshot:
            payload["budget_snapshot"] = self.budget_snapshot.to_dict()
        return payload


@dataclass
class ProblemSpec:
    """Problem definition and runtime policy."""

    problem_id: str
    title: str
    description: str
    task_type: ProblemType
    risk_level: RiskLevel = RiskLevel.LOW
    budget: BudgetConfig = field(default_factory=BudgetConfig)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "problem_id": self.problem_id,
            "title": self.title,
            "description": self.description,
            "task_type": self.task_type.value,
            "risk_level": self.risk_level.value,
            "budget": asdict(self.budget),
            "metadata": self.metadata,
        }




@dataclass
class JudgeDecision:
    """Full judge decision output."""

    score: JudgeScore
    action: BranchAction
    explanation: str
    cost: Optional[CostSnapshot] = None
    raw: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        payload = {"score": self.score.to_dict(), "action": self.action.value, "explanation": self.explanation}
        if self.cost:
            payload["cost"] = self.cost.to_dict()
        if self.raw:
            payload["raw"] = self.raw
        return payload

@dataclass
class MorningDigest:
    """Aggregated morning report for user-facing delivery."""

    problem_id: str
    summary: str
    top_branch: Optional[str]
    halting_proof: Optional[HaltingProof]
    efficiency_metrics: Dict[str, Any] = field(default_factory=dict)
    artifacts: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        payload = {
            "problem_id": self.problem_id,
            "summary": self.summary,
            "top_branch": self.top_branch,
            "efficiency_metrics": self.efficiency_metrics,
            "artifacts": self.artifacts,
        }
        if self.halting_proof:
            payload["halting_proof"] = self.halting_proof.to_dict()
        return payload


def now_utc() -> datetime:
    """Helper to standardise timestamp creation."""

    return datetime.now(timezone.utc)
