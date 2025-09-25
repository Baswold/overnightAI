"""Branch tree management utilities."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, Iterable, List, Optional

from .models import BranchAction, JudgeScore


class BranchStatus(str, Enum):
    ACTIVE = "active"
    PRUNED = "pruned"
    CONCLUDED = "concluded"


@dataclass
class BranchState:
    branch_id: str
    parent_id: Optional[str]
    depth: int
    status: BranchStatus = BranchStatus.ACTIVE
    judge_history: List[JudgeScore] = field(default_factory=list)
    validator_scores: List[float] = field(default_factory=list)
    novelty_scores: List[float] = field(default_factory=list)
    entropy_history: List[float] = field(default_factory=list)
    token_cost_history: List[float] = field(default_factory=list)
    cycles_without_progress: int = 0
    token_cost_worse_cycles: int = 0

    def record_cycle(
        self,
        score: JudgeScore,
        validator_score: Optional[float],
        token_cost_ratio: Optional[float] = None,
        entropy: Optional[float] = None,
    ) -> None:
        self.judge_history.append(score)
        if validator_score is not None:
            self.validator_scores.append(validator_score)
        self.novelty_scores.append(score.novelty_delta)
        if entropy is not None:
            self.entropy_history.append(entropy)
        if token_cost_ratio is not None:
            self.token_cost_history.append(token_cost_ratio)
        stagnant = score.stagnant_metrics()
        if stagnant >= 2:
            self.cycles_without_progress += 1
        else:
            self.cycles_without_progress = 0

    def apply_action(self, action: BranchAction) -> None:
        if action == BranchAction.PRUNE:
            self.status = BranchStatus.PRUNED
        elif action == BranchAction.CONCLUDE:
            self.status = BranchStatus.CONCLUDED


class ReasoningTree:
    """In-memory representation of the search tree."""

    def __init__(self) -> None:
        self.branches: Dict[str, BranchState] = {}
        self.children: Dict[str, List[str]] = {}

    def register_branch(self, branch_id: str, parent_id: Optional[str]) -> BranchState:
        depth = self.branches[parent_id].depth + 1 if parent_id else 0
        state = BranchState(branch_id=branch_id, parent_id=parent_id, depth=depth)
        self.branches[branch_id] = state
        if parent_id:
            self.children.setdefault(parent_id, []).append(branch_id)
        return state

    def get(self, branch_id: str) -> BranchState:
        return self.branches[branch_id]

    def active_branches(self) -> Iterable[BranchState]:
        return (branch for branch in self.branches.values() if branch.status == BranchStatus.ACTIVE)

    def mark_action(self, branch_id: str, action: BranchAction) -> None:
        self.branches[branch_id].apply_action(action)

    def record_cycle(
        self,
        branch_id: str,
        judge_score: JudgeScore,
        validator_score: Optional[float],
        token_cost_ratio: Optional[float] = None,
        entropy: Optional[float] = None,
    ) -> None:
        self.branches[branch_id].record_cycle(judge_score, validator_score, token_cost_ratio, entropy)

    def concluded_branches(self) -> List[BranchState]:
        return [branch for branch in self.branches.values() if branch.status == BranchStatus.CONCLUDED]

    def prune_branch(self, branch_id: str) -> None:
        self.mark_action(branch_id, BranchAction.PRUNE)
        for child in self.children.get(branch_id, []):
            self.prune_branch(child)
