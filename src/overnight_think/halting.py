"""Halting contracts per problem type."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Optional

from .models import BranchAction, HaltingProof, JudgeScore, ProblemType, ValidatorResult


@dataclass
class BranchHaltingState:
    consecutive_small_improvements: int = 0
    stagnation_cycles: int = 0
    success_logged: bool = False
    best_validator_score: float = 0.0
    last_validator_score: float = 0.0


class HaltingManager:
    def __init__(self, problem_type: ProblemType) -> None:
        self.problem_type = problem_type
        self.state: Dict[str, BranchHaltingState] = {}
        self.halted: Optional[HaltingProof] = None

    def observe(
        self,
        branch_id: str,
        score: JudgeScore,
        validator: Optional[ValidatorResult],
        action: BranchAction,
    ) -> Optional[HaltingProof]:
        state = self.state.setdefault(branch_id, BranchHaltingState())
        if validator:
            improvement = validator.score - state.last_validator_score
            state.last_validator_score = validator.score
            state.best_validator_score = max(state.best_validator_score, validator.score)

            threshold = 0.01
            if self.problem_type == ProblemType.OPTIMIZATION:
                threshold = 0.005
            if abs(improvement) < threshold:
                state.consecutive_small_improvements += 1
            else:
                state.consecutive_small_improvements = 0

            self._check_success(branch_id, state, validator)
        else:
            state.consecutive_small_improvements = 0

        stagnant_metrics = score.stagnant_metrics()
        if stagnant_metrics >= 3:
            state.stagnation_cycles += 1
        else:
            state.stagnation_cycles = 0

        if action == BranchAction.CONCLUDE and state.success_logged:
            self.halted = HaltingProof(
                reason="Judge concluded after success thresholds hit",
                thresholds_hit=self._thresholds(branch_id),
                branch_ids=[branch_id],
            )
        elif self.problem_type == ProblemType.OPTIMIZATION and state.consecutive_small_improvements >= 50:
            self.halted = HaltingProof(
                reason="Optimization improvement stagnated for 50 iterations",
                thresholds_hit=self._thresholds(branch_id),
                branch_ids=[branch_id],
            )
        elif self.problem_type in {ProblemType.PLANNING, ProblemType.RESEARCH} and state.stagnation_cycles >= 3:
            self.halted = HaltingProof(
                reason="Planning branches converged for 3 cycles",
                thresholds_hit=self._thresholds(branch_id),
                branch_ids=[branch_id],
            )
        return self.halted

    def _check_success(
        self,
        branch_id: str,
        state: BranchHaltingState,
        validator: ValidatorResult,
    ) -> None:
        details = validator.details
        if self.problem_type == ProblemType.CODE:
            seeds = details.get("seeds_passed", 0)
            coverage = details.get("coverage", 0.0)
            if seeds >= 3 and coverage >= 0.8:
                state.success_logged = True
                if state.consecutive_small_improvements >= 3:
                    self.halted = HaltingProof(
                        reason="Code contract satisfied (tests & coverage)",
                        thresholds_hit=self._thresholds(branch_id),
                        branch_ids=[branch_id],
                    )
        elif self.problem_type == ProblemType.OPTIMIZATION:
            improvement = details.get("recent_improvement", 1.0)
            if improvement < 0.005 and state.consecutive_small_improvements >= 50:
                state.success_logged = True
                self.halted = HaltingProof(
                    reason="Optimization improvement below 0.5% for 50 iterations",
                    thresholds_hit=self._thresholds(branch_id),
                    branch_ids=[branch_id],
                )
        elif self.problem_type in {ProblemType.PLANNING, ProblemType.RESEARCH}:
            similarity = details.get("top_branch_similarity", 0.0)
            new_info_rate = details.get("new_info_rate", 1.0)
            if similarity > 0.9 and new_info_rate < 0.1:
                state.success_logged = True

    def _thresholds(self, branch_id: str) -> Dict[str, float]:
        state = self.state[branch_id]
        return {
            "best_validator_score": state.best_validator_score,
            "last_validator_score": state.last_validator_score,
            "consecutive_small_improvements": state.consecutive_small_improvements,
        }
