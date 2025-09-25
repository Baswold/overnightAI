"""Judge agent that scores progress and decides next actions."""

from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher
from statistics import mean
from typing import Iterable, List, Optional

from ..branch import BranchState
from ..budget import BudgetManager
from ..models import (
    BranchAction,
    JudgeDecision,
    JudgeScore,
    ProblemSpec,
    Role,
    ValidatorResult,
)
from ..utils import shannon_entropy
from .base import Agent, AgentBackend, AgentConfig, GenerationResult


@dataclass
class JudgeContext:
    proposal_history: List[str]
    critique_history: List[str]
    validator_history: List[ValidatorResult]


class Judge(Agent):
    def __init__(self, config: AgentConfig, backend: AgentBackend) -> None:
        super().__init__(Role.JUDGE, config, backend)

    def evaluate(
        self,
        problem: ProblemSpec,
        branch: BranchState,
        proposal: str,
        critique: str,
        validator: Optional[ValidatorResult],
        cost_ratio: Optional[float],
        budget: BudgetManager,
        context: JudgeContext,
    ) -> JudgeDecision:
        novelty = self._novelty_delta(proposal, context.proposal_history)
        validator_delta = self._validator_delta(validator, branch)
        entropy_delta = self._entropy_delta(proposal, branch)
        token_cost_delta = self._token_cost_delta(cost_ratio, branch)

        score = JudgeScore(
            novelty_delta=novelty,
            validator_delta=validator_delta,
            entropy_delta=entropy_delta,
            token_cost_delta=token_cost_delta,
        )

        action = self._decide_action(branch, score)
        explanation_generation = self._explain(
            problem, branch, proposal, critique, score, action, validator
        )
        decision = JudgeDecision(
            score=score,
            action=action,
            explanation=explanation_generation.text,
            cost=explanation_generation.cost,
        )
        decision.raw["token_cost_ratio"] = cost_ratio
        decision.raw["budget"] = budget.ledger.as_dict()
        decision.raw["judge_generation"] = explanation_generation.raw
        return decision

    def _novelty_delta(self, proposal: str, history: Iterable[str]) -> float:
        history = list(history)
        if not history:
            return 1.0
        highest_similarity = max(
            SequenceMatcher(None, proposal, prev).ratio() for prev in history
        )
        return max(0.0, 1.0 - highest_similarity)

    def _validator_delta(self, validator: Optional[ValidatorResult], branch: BranchState) -> float:
        if not validator:
            return 0.0
        previous = branch.validator_scores[-1] if branch.validator_scores else 0.0
        delta = validator.score - previous
        return max(0.0, min(1.0, delta))

    def _entropy_delta(self, proposal: str, branch: BranchState) -> float:
        tokens = proposal.split()
        entropy_now = shannon_entropy(tokens)
        previous_entropy = mean(branch.entropy_history) if branch.entropy_history else 0.0
        delta = entropy_now - previous_entropy
        return max(-1.0, min(1.0, delta))

    def _token_cost_delta(self, cost_ratio: Optional[float], branch: BranchState) -> float:
        if cost_ratio is None:
            return 0.0
        previous = branch.token_cost_history[-1] if branch.token_cost_history else cost_ratio
        if previous == 0:
            return 0.0
        delta = (cost_ratio - previous) / previous
        if delta > 0:
            branch.token_cost_worse_cycles += 1
        else:
            branch.token_cost_worse_cycles = 0
        return delta

    def _decide_action(self, branch: BranchState, score: JudgeScore) -> BranchAction:
        stagnant = score.stagnant_metrics()
        if score.token_cost_delta > 0.25 and branch.token_cost_worse_cycles >= 3:
            return BranchAction.PRUNE
        if stagnant >= 3 and branch.cycles_without_progress >= 1:
            return BranchAction.CONCLUDE
        if stagnant >= 2 and branch.cycles_without_progress >= 1:
            return BranchAction.PIVOT
        return BranchAction.CONTINUE

    def _explain(
        self,
        problem: ProblemSpec,
        branch: BranchState,
        proposal: str,
        critique: str,
        score: JudgeScore,
        action: BranchAction,
        validator: Optional[ValidatorResult],
    ) -> GenerationResult:
        details = (
            f"Judge decision for branch {branch.branch_id} on '{problem.title}'.\n"
            f"Novelty Δ: {score.novelty_delta:.2f}, Validator Δ: {score.validator_delta:.2f}, "
            f"Entropy Δ: {score.entropy_delta:.2f}, Token cost Δ: {score.token_cost_delta:.2f}.\n"
            f"Validator status: {validator.score:.2f} ({'pass' if validator.passed else 'fail'})"
            if validator
            else "Validator not available this cycle."
        )
        prompt = (
            f"{details}\n\n"
            f"Thinker proposal summary:\n{proposal[:500]}\n\n"
            f"Cynic critique summary:\n{critique[:500]}\n\n"
            f"Given the metrics, justify the {action.value} action in 3 sentences."
        )
        generation = self.generate(prompt)
        generation.raw.setdefault("prompt", prompt)
        return generation
