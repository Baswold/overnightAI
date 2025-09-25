"""System-wide configuration helpers."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .models import BudgetConfig


@dataclass
class HardwareProfile:
    """Basic hardware descriptors used to tune concurrency."""

    total_ram_gb: int

    def recommended_parallel_branches(self) -> int:
        if self.total_ram_gb < 12:
            return 1
        if self.total_ram_gb < 24:
            return 2
        return 4


@dataclass
class StoragePaths:
    base_dir: Path
    runs_dir: Path
    artifacts_dir: Path

    @classmethod
    def default(cls, root: Optional[Path] = None) -> "StoragePaths":
        root = root or Path.cwd()
        runs = root / "data" / "runs"
        artifacts = root / "data" / "artifacts"
        runs.mkdir(parents=True, exist_ok=True)
        artifacts.mkdir(parents=True, exist_ok=True)
        return cls(base_dir=root, runs_dir=runs, artifacts_dir=artifacts)


@dataclass
class SystemConfig:
    """Aggregated configuration for a reasoning run."""

    hardware: HardwareProfile = field(default_factory=lambda: HardwareProfile(total_ram_gb=16))
    storage: StoragePaths = field(default_factory=StoragePaths.default)

    def apply_to_budget(self, budget: BudgetConfig) -> BudgetConfig:
        budget.max_parallel_branches = min(
            budget.max_parallel_branches, self.hardware.recommended_parallel_branches()
        )
        return budget


DEFAULT_CONFIG = SystemConfig()
