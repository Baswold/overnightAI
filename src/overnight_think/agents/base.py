"""Agent abstractions for Thinker, Cynic, and Judge."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional, Protocol

from ..models import CostSnapshot, Role


@dataclass
class AgentConfig:
    model: str
    temperature: float = 0.7
    top_p: float = 0.9
    max_output_tokens: Optional[int] = None


@dataclass
class GenerationResult:
    text: str
    cost: CostSnapshot
    raw: Dict[str, Any]


class AgentBackend(Protocol):
    """Protocol that backends must satisfy."""

    def generate(
        self,
        role: Role,
        config: AgentConfig,
        prompt: str,
        context: Optional[Dict[str, Any]] = None,
    ) -> GenerationResult:
        ...


class Agent:
    """Shared base functionality for all agents."""

    def __init__(
        self,
        role: Role,
        config: AgentConfig,
        backend: AgentBackend,
    ) -> None:
        self.role = role
        self.config = config
        self.backend = backend

    def generate(self, prompt: str, context: Optional[Dict[str, Any]] = None) -> GenerationResult:
        return self.backend.generate(self.role, self.config, prompt, context=context)
