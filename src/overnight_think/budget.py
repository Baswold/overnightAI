"""Budget tracking and enforcement."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict

from .models import BudgetConfig, BudgetLedger, BudgetUsage


@dataclass
class BranchEnvelope:
    """Per-branch budget allocation."""

    token_budget: int
    wall_time_seconds: int


class BudgetManager:
    def __init__(self, config: BudgetConfig) -> None:
        self.config = config
        self.ledger = BudgetLedger(config=config)
        self.envelopes: Dict[str, BranchEnvelope] = {}

    def envelope_for(self, branch_id: str) -> BranchEnvelope:
        if branch_id not in self.envelopes:
            tokens = max(1, self.config.token_budget // max(1, self.config.max_parallel_branches))
            seconds = max(1, self.config.wall_time_budget_seconds // max(1, self.config.max_parallel_branches))
            self.envelopes[branch_id] = BranchEnvelope(token_budget=tokens, wall_time_seconds=seconds)
        return self.envelopes[branch_id]

    def record_usage(
        self,
        branch_id: str,
        tokens_in: int,
        tokens_out: int,
        seconds: float,
    ) -> BudgetUsage:
        usage = self.ledger.total_usage
        usage.tokens_in += tokens_in
        usage.tokens_out += tokens_out
        usage.seconds += seconds

        branch_usage = self.ledger.envelope_for_branch(branch_id)
        branch_usage.tokens_in += tokens_in
        branch_usage.tokens_out += tokens_out
        branch_usage.seconds += seconds
        return branch_usage

    def should_terminate_branch(self, branch_id: str, validator_improved: bool) -> bool:
        branch_usage = self.ledger.envelope_for_branch(branch_id)
        envelope = self.envelope_for(branch_id)
        total_tokens = branch_usage.tokens_in + branch_usage.tokens_out
        over_budget = total_tokens > envelope.token_budget * 1.2
        over_time = branch_usage.seconds > envelope.wall_time_seconds * 1.2
        if (over_budget or over_time) and not validator_improved:
            return True
        return False

    def update_parallel_branches(self, count: int) -> None:
        self.ledger.total_usage.parallel_branches = count

    def efficiency_snapshot(self) -> Dict[str, float]:
        usage = self.ledger.total_usage
        total_tokens = usage.tokens_in + usage.tokens_out or 1
        return {
            "tokens_in": usage.tokens_in,
            "tokens_out": usage.tokens_out,
            "seconds": usage.seconds,
            "tokens_per_second": total_tokens / max(usage.seconds, 1),
        }
