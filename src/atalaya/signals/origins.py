"""Reglas de mismo origen y recuento de orígenes independientes (T060, research.md §8).

Paso 1: un par es candidato si su similitud ≥ `same_fact` y sus fechas están dentro de
`same_fact_window_days`. Paso 2a: reglas explicables (URL canónica, copia casi literal,
marcador de agencia). Paso 2b (en `grouping`): el modelo, si ninguna regla resuelve el par.

«No se sabe» cuenta como un solo origen, y el modelo nunca crea independencia entre documentos
de la misma fuente: así se evita la falsa corroboración.
"""

from __future__ import annotations

import re
import string
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import parse_qsl, urlencode, urlsplit

from atalaya.config import Thresholds
from atalaya.db.models import PairDecidedBy, PairOrigin

# Frases del principio y del final donde suele ir la firma de agencia.
MARKER_SCAN_SENTENCES = 3
# Copia casi literal (decisión del analista, 2026-12-28): al menos la mitad de las frases del
# documento más corto y al menos 3 frases comunes, sin contar las frases de plantilla.
NEAR_DUPLICATE_MIN_SHARED = 3
# Plantilla: frase que aparece en más del 20 % de los documentos de su fuente (y en al menos 2).
BOILERPLATE_SHARE = 0.2
BOILERPLATE_MIN_DOCUMENTS = 2
_PUNCTUATION = str.maketrans("", "", string.punctuation + "«»“”‘’¿¡…–—")
_SPACES = re.compile(r"\s+")


@dataclass(frozen=True)
class DocView:
    """Lo que las reglas necesitan de un documento."""

    id: int
    source_id: int
    url: str
    sentences: tuple[str, ...]
    date: datetime  # publicación, o recogida si la publicación es desconocida


@dataclass(frozen=True)
class RuleResult:
    decided_by: PairDecidedBy
    same_fact: bool | None  # None: la regla fija el origen y el modelo decide el hecho
    origin: PairOrigin
    marker: str | None


@dataclass(frozen=True)
class OriginLink:
    a: int
    b: int
    origin: PairOrigin


def is_candidate(similarity: float, a: DocView, b: DocView, thresholds: Thresholds) -> bool:
    days = abs((a.date - b.date).total_seconds()) / 86400
    return similarity >= thresholds.same_fact and days <= thresholds.same_fact_window_days


def canonical_url(url: str) -> str:
    parts = urlsplit(url.strip())
    host = parts.netloc.lower().removeprefix("www.")
    query = urlencode(
        [(k, v) for k, v in parse_qsl(parts.query) if not k.lower().startswith("utm_")]
    )
    path = parts.path.rstrip("/")
    return f"{host}{path}" + (f"?{query}" if query else "")


def _normalized(sentence: str) -> str:
    text = unicodedata.normalize("NFKC", sentence).casefold().translate(_PUNCTUATION)
    return _SPACES.sub(" ", text).strip()


def boilerplate_sentences(docs: Iterable[DocView]) -> dict[int, set[str]]:
    """Frases de plantilla por fuente ("Vídeos relacionados:", "Leer más."), normalizadas."""
    by_source: dict[int, list[set[str]]] = {}
    for doc in docs:
        sentences = {s for s in (_normalized(x) for x in doc.sentences) if s}
        by_source.setdefault(doc.source_id, []).append(sentences)
    result: dict[int, set[str]] = {}
    for source_id, documents in by_source.items():
        counts: dict[str, int] = {}
        for sentences in documents:
            for sentence in sentences:
                counts[sentence] = counts.get(sentence, 0) + 1
        result[source_id] = {
            sentence
            for sentence, n in counts.items()
            if n >= BOILERPLATE_MIN_DOCUMENTS and n > BOILERPLATE_SHARE * len(documents)
        }
    return result


def _content_sentences(doc: DocView, boilerplate: Mapping[int, set[str]]) -> list[str]:
    template = boilerplate.get(doc.source_id, set())
    return [s for s in (_normalized(x) for x in doc.sentences) if s and s not in template]


def near_duplicate(
    a: DocView, b: DocView, boilerplate: Mapping[int, set[str]] | None = None
) -> bool:
    """Copia casi literal: sin contar la plantilla de cada fuente, al menos la mitad de las frases
    del documento más corto aparecen idénticas en el otro, y son al menos 3."""
    template = boilerplate or {}
    short, long = sorted(
        (_content_sentences(a, template), _content_sentences(b, template)), key=len
    )
    if not short:
        return False
    long_set = set(long)
    shared = sum(1 for s in short if s in long_set)
    return shared >= NEAR_DUPLICATE_MIN_SHARED and shared * 2 >= len(short)


def _markers_in(doc: DocView, markers: Iterable[str]) -> set[str]:
    edges = doc.sentences[:MARKER_SCAN_SENTENCES] + doc.sentences[-MARKER_SCAN_SENTENCES:]
    text = " ".join(edges)
    return {m for m in markers if re.search(rf"(?<!\w){re.escape(m)}(?!\w)", text)}


def apply_rules(
    a: DocView,
    b: DocView,
    markers: Sequence[str],
    boilerplate: Mapping[int, set[str]] | None = None,
) -> RuleResult | None:
    if canonical_url(a.url) == canonical_url(b.url):
        return RuleResult(PairDecidedBy.RULE_CANONICAL, True, PairOrigin.SAME, a.url)
    if near_duplicate(a, b, boilerplate):
        return RuleResult(PairDecidedBy.RULE_NEAR_DUPLICATE, True, PairOrigin.SAME, None)
    common = _markers_in(a, markers) & _markers_in(b, markers)
    if common:
        marker = sorted(common, key=list(markers).index)[0]
        return RuleResult(PairDecidedBy.RULE_AGENCY, None, PairOrigin.SAME, marker)
    return None


def effective_origin(a: DocView, b: DocView, origin: PairOrigin) -> PairOrigin:
    """El modelo no crea independencia entre documentos de la misma fuente."""
    if origin == PairOrigin.INDEPENDENT and a.source_id == b.source_id:
        return PairOrigin.SAME
    return origin


def count_origins(docs: Sequence[DocView], links: Iterable[OriginLink]) -> tuple[int, int]:
    """(orígenes independientes, de ellos indeterminados) entre `docs`.

    Se unen los documentos de la misma fuente y los pares con origen «mismo» o «no se sabe».
    Un origen es indeterminado si alguna de sus uniones es «no se sabe».
    """
    parent = {d.id: d.id for d in docs}

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(x: int, y: int) -> None:
        parent[find(x)] = find(y)

    by_source: dict[int, int] = {}
    for doc in docs:
        if doc.source_id in by_source:
            union(doc.id, by_source[doc.source_id])
        by_source.setdefault(doc.source_id, doc.id)
    unknown: list[int] = []
    for link in links:
        if link.a not in parent or link.b not in parent:
            continue
        if link.origin in (PairOrigin.SAME, PairOrigin.UNKNOWN):
            union(link.a, link.b)
        if link.origin == PairOrigin.UNKNOWN:
            unknown.append(link.a)
    roots = {find(d.id) for d in docs}
    undetermined = {find(x) for x in unknown}
    return len(roots), len(undetermined)
