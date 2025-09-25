"""Lightweight reference backend implementations."""

from __future__ import annotations

import random
import time
from typing import Dict, Optional

from ..models import CostSnapshot, Role
from .base import AgentBackend, AgentConfig, GenerationResult


class EchoBackend(AgentBackend):
    """Deterministic backend that mirrors the prompt for dry runs."""

    def generate(
        self,
        role: Role,
        config: AgentConfig,
        prompt: str,
        context: Optional[Dict] = None,
    ) -> GenerationResult:
        random.seed(context.get("seed") if context else None)
        text = f"[{role.value}] {prompt.strip()}"
        tokens = len(text.split())
        seconds = 0.01 + random.random() * 0.01
        cost = CostSnapshot(tokens_in=len(prompt.split()), tokens_out=tokens, seconds=seconds)
        return GenerationResult(text=text, cost=cost, raw={"backend": "echo"})


class TemplateBackend(AgentBackend):
    """Backend returning canned responses for quick experimentation."""

    def __init__(self, templates: Dict[Role, str]) -> None:
        self.templates = templates

    def generate(
        self,
        role: Role,
        config: AgentConfig,
        prompt: str,
        context: Optional[Dict] = None,
    ) -> GenerationResult:
        text = self.templates.get(role, "")
        cost = CostSnapshot(tokens_in=len(prompt.split()), tokens_out=len(text.split()), seconds=0.01)
        return GenerationResult(text=text, cost=cost, raw={"backend": "template"})
