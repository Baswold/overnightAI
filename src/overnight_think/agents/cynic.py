"""Cynic agent implementation."""

from __future__ import annotations

from typing import Dict, Iterable, Optional

from ..branch import BranchState
from ..models import ProblemSpec, Role
from .base import Agent, AgentBackend, AgentConfig, GenerationResult


class Cynic(Agent):
    def __init__(self, config: AgentConfig, backend: AgentBackend) -> None:
        super().__init__(Role.CYNIC, config, backend)

    def critique(
        self,
        problem: ProblemSpec,
        proposal: str,
        branch: BranchState,
        prior_critiques: Optional[Iterable[str]] = None,
        extras: Optional[Dict] = None,
    ) -> GenerationResult:
        prior = "\n".join(c.strip() for c in prior_critiques or [])
        prompt = (
            f"You are the Cynic reviewing the Thinker's latest idea for '{problem.title}'.\n"
            f"Problem type: {problem.task_type.value}.\n"
            f"Thinker's proposal:\n{proposal}\n\n"
            "Identify failure modes, missing assumptions, and risks. Be precise but constructive."
        )
        if prior:
            prompt += f"\n\nPrevious critiques for context:\n{prior}"
        context = {"branch_id": branch.branch_id}
        if extras:
            context.update(extras)
        result = self.generate(prompt, context=context)
        result.raw.setdefault("prompt", prompt)
        return result
