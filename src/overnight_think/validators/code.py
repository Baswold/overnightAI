"""Code validator leveraging pytest runs."""

from __future__ import annotations

import os
import re
import subprocess
import time
from pathlib import Path
from typing import Dict, List, Optional

from ..branch import BranchState
from ..models import ProblemSpec, ValidatorResult
from .base import BaseValidator


class CodeValidator(BaseValidator):
    name = "code"

    def __init__(
        self,
        project_root: Path,
        seeds: Optional[List[int]] = None,
        extra_args: Optional[List[str]] = None,
    ) -> None:
        self.project_root = project_root
        self.seeds = seeds or [1337, 2027, 3141]
        self.extra_args = extra_args or []

    def run(
        self,
        problem: ProblemSpec,
        branch: BranchState,
        proposal: str,
        critique: str,
        cycle: int,
    ) -> Optional[ValidatorResult]:
        tests_path = problem.metadata.get("tests_path", "tests")
        tests_dir = (self.project_root / tests_path).resolve()
        if not tests_dir.exists():
            return None

        passes = 0
        total_runs = 0
        total_tests = 0
        coverage_scores: List[float] = []
        duration = 0.0
        errors: List[str] = []

        for seed in self.seeds:
            total_runs += 1
            result = self._run_pytest(tests_dir, seed)
            duration += result["duration"]
            if result["error"]:
                errors.append(result["error"])
                continue
            passes += 1 if result["tests_failed"] == 0 else 0
            total_tests += result["tests_total"]
            coverage_scores.append(result.get("coverage", 0.0))

        coverage = min(coverage_scores) if coverage_scores else 0.0
        score = passes / max(total_runs, 1)
        passed = passes == total_runs and coverage >= 0.8
        details: Dict[str, object] = {
            "seeds": self.seeds,
            "seeds_passed": passes,
            "runs": total_runs,
            "tests_total": total_tests,
            "coverage": coverage,
            "duration_seconds": duration,
            "errors": errors,
        }
        return ValidatorResult(
            name=self.name,
            score=score,
            passed=passed,
            details=details,
        )

    def _run_pytest(self, tests_dir: Path, seed: int) -> Dict[str, object]:
        env = os.environ.copy()
        env["PYTHONHASHSEED"] = str(seed)
        cmd = ["python", "-m", "pytest", "-q", str(tests_dir)] + self.extra_args
        start = time.time()
        try:
            proc = subprocess.run(
                cmd,
                cwd=self.project_root,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
        except FileNotFoundError as exc:
            return {
                "tests_failed": 1,
                "tests_total": 0,
                "coverage": 0.0,
                "duration": 0.0,
                "error": str(exc),
            }
        duration = time.time() - start
        stdout = proc.stdout + proc.stderr
        passed = self._extract_count(stdout, r"(\d+) passed")
        failed = self._extract_count(stdout, r"(\d+) failed")
        total = (passed or 0) + (failed or 0)
        coverage = self._extract_coverage(stdout)
        error_msg = None if proc.returncode == 0 else stdout.strip()
        return {
            "tests_failed": failed or 0,
            "tests_total": total,
            "coverage": coverage,
            "duration": duration,
            "error": error_msg,
        }

    @staticmethod
    def _extract_count(text: str, pattern: str) -> Optional[int]:
        match = re.search(pattern, text)
        if match:
            return int(match.group(1))
        return None

    @staticmethod
    def _extract_coverage(text: str) -> float:
        match = re.search(r"TOTAL\s+\d+\s+\d+\s+(\d+)%", text)
        if match:
            return int(match.group(1)) / 100
        return 0.0
