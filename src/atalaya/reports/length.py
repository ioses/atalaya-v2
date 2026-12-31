"""Cuerpo del informe y su extensión (FR-026).

El cuerpo tiene las secciones con sus afirmaciones (salvo la nota metodológica), la matriz 2×2
con una línea por escenario y los indicadores clave (marcados por el analista; por defecto, el
primero de cada escenario). Las
narrativas completas, todos los indicadores, la nota metodológica, las fuentes y las notas con
citas van en anexos. El aviso de extensión mide solo el cuerpo.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from atalaya.db.models import Claim, ClaimSection

ANNEX_SECTIONS = frozenset({ClaimSection.METHODOLOGY})


def key_signposts(scenario_set: Mapping[str, Any]) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """(escenario, indicador) de los indicadores marcados como clave, en el orden del conjunto.
    Las instantáneas anteriores a la marca no la tienen: en ellas, el primero de cada escenario
    (el valor por defecto de la marca)."""
    found = []
    for sc in scenario_set.get("scenarios", []):
        signposts = sc["signposts"]
        if signposts and all("key" not in g for g in signposts):
            found.append((sc, signposts[0]))
        else:
            found += [(sc, g) for g in signposts if g.get("key")]
    return found


def _words(text: str) -> int:
    return len(text.split())


def body_word_count(claims: Iterable[Claim], snapshot: Mapping[str, Any]) -> int:
    words = sum(_words(c.text) for c in claims if c.section not in ANNEX_SECTIONS)
    scenario_set = snapshot.get("scenario_set") or {}
    words += sum(_words(sc["name"]) for sc in scenario_set.get("scenarios", []))
    words += sum(
        _words(f"{g['observable']} {g['threshold']} {g['tracking_source']}")
        for _, g in key_signposts(scenario_set)
    )
    return words
