"""Ranking de señales candidatas (T060, research.md §9, FR-014).

Puntuación = relevancia × novedad. Se eligen las 8 mejores y 2 huecos reservados para las
mejores candidatas con pocas menciones (≤ 2 orígenes independientes) que no estén ya entre las
8; si no hay suficientes, los huecos se rellenan con las siguientes del ranking.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

MAX_PROPOSALS = 10
RESERVED_SLOTS = 2
WEAK_MAX_ORIGINS = 2  # «pocas menciones» (spec, clarify)


@dataclass(frozen=True)
class Candidate:
    key: int
    doc_ids: tuple[int, ...]
    relevance: float
    novelty: float
    origins: int

    @property
    def score(self) -> float:
        return self.relevance * self.novelty


def relevance(matched: set[str], total_keywords: int) -> float:
    if total_keywords <= 0:
        return 0.0
    return min(1.0, len(matched) / total_keywords)


def novelty(centroid: Sequence[float], existing: Sequence[Sequence[float]]) -> float:
    if not existing:
        return 1.0
    vector = np.asarray(centroid, dtype=float)
    others = np.asarray(existing, dtype=float)
    norms = np.linalg.norm(others, axis=1) * np.linalg.norm(vector)
    similarities = (others @ vector) / np.where(norms == 0, 1.0, norms)
    return float(min(1.0, max(0.0, 1.0 - float(similarities.max()))))


def select(
    candidates: Sequence[Candidate],
    limit: int = MAX_PROPOSALS,
    reserved: int = RESERVED_SLOTS,
) -> list[tuple[Candidate, bool]]:
    """Candidatas elegidas, con `True` si ocupan un hueco reservado (posible señal débil)."""
    ranked = sorted(candidates, key=lambda c: (-c.score, c.key))
    top = ranked[: limit - reserved]
    rest = ranked[limit - reserved :]
    weak = [c for c in rest if c.origins <= WEAK_MAX_ORIGINS][:reserved]
    chosen = [(c, False) for c in top] + [(c, True) for c in weak]
    picked = {c.key for c, _ in chosen}
    for c in rest:
        if len(chosen) >= limit:
            break
        if c.key not in picked:
            chosen.append((c, False))
            picked.add(c.key)
    return chosen
