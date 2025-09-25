"""Reasoning scheduler coordinating agents, validators, and halting."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Protocol

from .agents.cynic import Cynic
from .agents.judge import Judge, JudgeContext
from .agents.thinker import Thinker
from .branch import BranchState, ReasoningTree
from .budget import BudgetManager
from .halting import HaltingManager
from .models import (
    BranchAction,
    HaltingProof,
    JudgeDecision,
    MorningDigest,
    NodeRecord,
    ProblemSpec,
    Role,
    ValidatorResult,
    CostSnapshot,
    BudgetUsage,
)
from .storage import RunStorage
from .utils import prompt_hash, shannon_entropy


class ValidatorRunner(Protocol):
    def run(
        self,
        problem: ProblemSpec,
        branch: BranchState,
        proposal: str,
        critique: str,
        cycle: int,
    ) -> Optional[ValidatorResult]:
        ...


@dataclass
class RunOutcome:
    halting_proof: Optional[HaltingProof]
    top_branch: Optional[str]
    judge_decisions: List[JudgeDecision]


class ReasoningScheduler:
    def __init__(
        self,
        problem: ProblemSpec,
        thinker: Thinker,
        cynic: Cynic,
        judge: Judge,
        validator_runner: ValidatorRunner,
        storage: RunStorage,
    ) -> None:
        self.problem = problem
        self.thinker = thinker
        self.cynic = cynic
        self.judge = judge
        self.validator_runner = validator_runner
        self.storage = storage

        self.tree = ReasoningTree()
        self.root = self._create_branch(None)
        self.halting = HaltingManager(problem.task_type)
        self.budget = BudgetManager(problem.budget)

        self.transcripts: Dict[str, Dict[str, List[str]]] = {
            self.root.branch_id: {"proposals": [], "critiques": []}
        }
        self.validator_history: Dict[str, List[ValidatorResult]] = {
            self.root.branch_id: []
        }
        self.judge_decisions: List[JudgeDecision] = []

    def _create_branch(self, parent_id: Optional[str]) -> BranchState:
        branch_id = f"b_{uuid.uuid4().hex[:6]}"
        state = self.tree.register_branch(branch_id, parent_id)
        self.transcripts[branch_id] = {"proposals": [], "critiques": []}
        self.validator_history[branch_id] = []
        return state

    def active_branches(self) -> Iterable[BranchState]:
        active = list(self.tree.active_branches())
        limit = self.problem.budget.max_parallel_branches
        return active[:limit]

    def run(self, max_cycles: int = 50) -> RunOutcome:
        cycle = 0
        while cycle < max_cycles:
            active = list(self.active_branches())
            if not active:
                break
            self.budget.update_parallel_branches(len(active))

            for branch in active:
                decision = self._run_cycle(branch, cycle)
                if decision:
                    self.judge_decisions.append(decision)
                if self.halting.halted:
                    break
            if self.halting.halted:
                break
            cycle += 1

        top_branch = self._select_top_branch()
        return RunOutcome(
            halting_proof=self.halting.halted,
            top_branch=top_branch.branch_id if top_branch else None,
            judge_decisions=self.judge_decisions,
        )

    def _run_cycle(self, branch: BranchState, cycle: int) -> Optional[JudgeDecision]:
        transcript = self.transcripts[branch.branch_id]
        proposals = transcript["proposals"]
        critiques = transcript["critiques"]

        thinker_result = self.thinker.propose(
            self.problem,
            branch,
            critiques=critiques,
            extras={"cycle": cycle},
        )
        proposals.append(thinker_result.text)
        thinker_hash = prompt_hash(thinker_result.raw.get("prompt", ""))
        thinker_artifact = self.storage.save_text_artifact(
            branch.branch_id,
            f"thinker_cycle_{cycle}.txt",
            thinker_result.text,
        )
        thinker_record = NodeRecord(
            branch_id=branch.branch_id,
            parent_id=branch.parent_id,
            role=Role.THINKER,
            model=self.thinker.config.model,
            seed=None,
            temperature=self.thinker.config.temperature,
            top_p=self.thinker.config.top_p,
            prompt_hash=thinker_hash,
            output_ref=thinker_artifact,
            validator=None,
            judge_score=None,
            cost=thinker_result.cost,
            metadata={"cycle": cycle},
        )
        self.storage.append_node(thinker_record)
        branch_usage = self.budget.record_usage(
            branch.branch_id,
            thinker_result.cost.tokens_in,
            thinker_result.cost.tokens_out,
            thinker_result.cost.seconds,
        )

        cynic_result = self.cynic.critique(
            self.problem,
            thinker_result.text,
            branch,
            prior_critiques=critiques,
            extras={"cycle": cycle},
        )
        critiques.append(cynic_result.text)
        cynic_hash = prompt_hash(cynic_result.raw.get("prompt", ""))
        cynic_artifact = self.storage.save_text_artifact(
            branch.branch_id,
            f"cynic_cycle_{cycle}.txt",
            cynic_result.text,
        )
        cynic_record = NodeRecord(
            branch_id=branch.branch_id,
            parent_id=branch.parent_id,
            role=Role.CYNIC,
            model=self.cynic.config.model,
            seed=None,
            temperature=self.cynic.config.temperature,
            top_p=self.cynic.config.top_p,
            prompt_hash=cynic_hash,
            output_ref=cynic_artifact,
            validator=None,
            judge_score=None,
            cost=cynic_result.cost,
            metadata={"cycle": cycle},
        )
        self.storage.append_node(cynic_record)
        branch_usage = self.budget.record_usage(
            branch.branch_id,
            cynic_result.cost.tokens_in,
            cynic_result.cost.tokens_out,
            cynic_result.cost.seconds,
        )

        validator_result = self.validator_runner.run(
            self.problem,
            branch,
            thinker_result.text,
            cynic_result.text,
            cycle,
        )
        if validator_result:
            self.validator_history[branch.branch_id].append(validator_result)

        previous_score = branch.validator_scores[-1] if branch.validator_scores else 0.0
        validator_score = validator_result.score if validator_result else None
        delta = (
            validator_result.score - previous_score
            if validator_result
            else 0.0
        )
        tokens_this_cycle = (
            thinker_result.cost.tokens_out + cynic_result.cost.tokens_out
        )
        cost_ratio = (
            tokens_this_cycle / max(delta, 0.0001)
            if delta > 0
            else tokens_this_cycle
        )
        entropy = shannon_entropy(thinker_result.text.split())

        judge_context = JudgeContext(
            proposal_history=proposals[:-1],
            critique_history=critiques[:-1],
            validator_history=self.validator_history[branch.branch_id],
        )
        decision = self.judge.evaluate(
            self.problem,
            branch,
            thinker_result.text,
            cynic_result.text,
            validator_result,
            cost_ratio,
            self.budget,
            judge_context,
        )
        judge_prompt = decision.raw.get("judge_generation", {}).get("prompt", "")
        judge_hash = prompt_hash(judge_prompt)
        judge_artifact = self.storage.save_text_artifact(
            branch.branch_id,
            f"judge_cycle_{cycle}.txt",
            decision.explanation,
        )
        if decision.cost is not None:
            branch_usage = self.budget.record_usage(
                branch.branch_id,
                decision.cost.tokens_in,
                decision.cost.tokens_out,
                decision.cost.seconds,
            )
        budget_snapshot = BudgetUsage(
            tokens_in=branch_usage.tokens_in,
            tokens_out=branch_usage.tokens_out,
            seconds=branch_usage.seconds,
            parallel_branches=self.budget.ledger.total_usage.parallel_branches,
        )
        judge_record = NodeRecord(
            branch_id=branch.branch_id,
            parent_id=branch.parent_id,
            role=Role.JUDGE,
            model=self.judge.config.model,
            seed=None,
            temperature=self.judge.config.temperature,
            top_p=self.judge.config.top_p,
            prompt_hash=judge_hash,
            output_ref=judge_artifact,
            validator=validator_result,
            judge_score=decision.score,
            cost=decision.cost if decision.cost else CostSnapshot(0, 0, 0.0),
            budget_snapshot=budget_snapshot,
            metadata={"cycle": cycle, "action": decision.action.value},
        )
        self.storage.append_node(judge_record)

        self.tree.record_cycle(
            branch.branch_id,
            decision.score,
            validator_score,
            token_cost_ratio=cost_ratio,
            entropy=entropy,
        )
        halting = self.halting.observe(
            branch.branch_id,
            decision.score,
            validator_result,
            decision.action,
        )

        if self.budget.should_terminate_branch(branch.branch_id, delta > 0):
            self.tree.prune_branch(branch.branch_id)

        if decision.action == BranchAction.PIVOT:
            new_branch = self._create_branch(branch.branch_id)
            self.transcripts[new_branch.branch_id]["proposals"].extend(transcript["proposals"])
            self.transcripts[new_branch.branch_id]["critiques"].extend(transcript["critiques"])
        elif decision.action in {BranchAction.PRUNE, BranchAction.CONCLUDE}:
            self.tree.mark_action(branch.branch_id, decision.action)

        return decision

    def _select_top_branch(self) -> Optional[BranchState]:
        concluded = self.tree.concluded_branches()
        if concluded:
            concluded.sort(key=lambda b: (b.validator_scores[-1] if b.validator_scores else 0), reverse=True)
            return concluded[0]
        active = list(self.tree.active_branches())
        if not active:
            return None
        active.sort(key=lambda b: (b.validator_scores[-1] if b.validator_scores else 0), reverse=True)
        return active[0]

    def build_digest(self, outcome: RunOutcome) -> MorningDigest:
        summary = (
            "Run halted due to contract satisfaction."
            if outcome.halting_proof
            else "Run reached max cycles without contract satisfaction."
        )
        metrics = self.budget.efficiency_snapshot()
        artifacts = []
        if outcome.top_branch:
            artifacts = [
                str(self.storage.run_dir / "artifacts" / outcome.top_branch)
            ]
        return MorningDigest(
            problem_id=self.problem.problem_id,
            summary=summary,
            top_branch=outcome.top_branch,
            halting_proof=outcome.halting_proof,
            efficiency_metrics=metrics,
            artifacts=artifacts,
        )
