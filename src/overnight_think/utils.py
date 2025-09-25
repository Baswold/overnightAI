"""Miscellaneous helper utilities."""

from __future__ import annotations

import hashlib
from typing import Iterable


def prompt_hash(*parts: str) -> str:
    """Compute a stable hash for a prompt and its context."""

    sha = hashlib.sha256()
    for part in parts:
        sha.update(part.encode("utf-8"))
    return sha.hexdigest()


def shannon_entropy(tokens: Iterable[str]) -> float:
    from math import log

    counts = {}
    total = 0
    for token in tokens:
        counts[token] = counts.get(token, 0) + 1
        total += 1
    if total == 0:
        return 0.0
    entropy = 0.0
    for count in counts.values():
        p = count / total
        entropy -= p * log(p, 2)
    return entropy
