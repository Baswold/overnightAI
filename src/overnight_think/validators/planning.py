"""Planning/research validator using simple similarity heuristics."""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Dict, List, Tuple

from ..branch import BranchState
from ..models import ProblemSpec, ValidatorResult
from .base import BaseValidator


class PlanningValidator(BaseValidator):
    name = "planning"

    def __init__(self) -> None:
        self.sentences_per_branch: Dict[Tuple[str, str], List[str]] = {}

    def run(
        self,
        problem: ProblemSpec,
        branch: BranchState,
        proposal: str,
        critique: str,
        cycle: int,
    ) -> ValidatorResult:
        sentences = self._extract_sentences(proposal)
        key = (problem.problem_id, branch.branch_id)
        previous = self.sentences_per_branch.get(key, [])
        similarity = self._similarity(previous, sentences)
        new_info_rate = self._new_info_rate(previous, sentences)
        self.sentences_per_branch[key] = sentences
        score = max(0.0, min(1.0, 1.0 - min(new_info_rate, 1.0)))
        passed = similarity >= 0.9 and new_info_rate <= 0.1
        details = {
            "top_branch_similarity": similarity,
            "new_info_rate": new_info_rate,
            "sentence_count": len(sentences),
            "cycle": cycle,
        }
        return ValidatorResult(
            name=self.name,
            score=score,
            passed=passed,
            details=details,
        )

    @staticmethod
    def _extract_sentences(text: str) -> List[str]:
        candidates = re.split(r"[\n\.;]+", text)
        return [sentence.strip() for sentence in candidates if sentence.strip()]

    @staticmethod
    def _similarity(previous: List[str], current: List[str]) -> float:
        if not previous or not current:
            return 0.0
        prev_text = " ".join(previous)
        curr_text = " ".join(current)
        return SequenceMatcher(None, prev_text, curr_text).ratio()

    @staticmethod
    def _new_info_rate(previous: List[str], current: List[str]) -> float:
        if not current:
            return 0.0
        prev_set = set(previous)
        new_items = [sentence for sentence in current if sentence not in prev_set]
        return len(new_items) / len(current)
