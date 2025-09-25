"""Thinker agent implementation."""

from __future__ import annotations

from typing import Dict, Iterable, Optional

from ..branch import BranchState
from ..models import ProblemSpec, Role
from .base import Agent, AgentBackend, AgentConfig, GenerationResult


class Thinker(Agent):
    def __init__(self, config: AgentConfig, backend: AgentBackend) -> None:
        super().__init__(Role.THINKER, config, backend)

    def propose(
        self,
        problem: ProblemSpec,
        branch: BranchState,
        critiques: Optional[Iterable[str]] = None,
        extras: Optional[Dict] = None,
    ) -> GenerationResult:
        critiques_text = "\n".join(c.strip() for c in critiques or [])
        prompt = (
            f"You are the Thinker working on problem '{problem.title}' (type: {problem.task_type.value}).\n"
            f"Problem description:\n{problem.description}\n\n"
        )
        if branch.depth:
            prompt += f"This is branch {branch.branch_id} at depth {branch.depth}.\n"
        if critiques_text:
            prompt += f"Consider the following critiques before proposing the next step:\n{critiques_text}\n\n"
        prompt += "Provide the next concrete step or solution idea in under 200 words."
        context = {"branch_id": branch.branch_id}
        if extras:
            context.update(extras)
        result = self.generate(prompt, context=context)
        result.raw.setdefault("prompt", prompt)
        return result
