"""Verificador de trazabilidad (T079; research.md §11; FR-028–FR-031a, SC-001–SC-004).

Función pura sobre los datos ya cargados: no lee la base ni cambia nada. Devuelve la lista de
fallos; una sola afirmación fallida basta para bloquear el informe. Aunque las citas las copia
el sistema desde el contenido guardado, todas las reglas se comprueban igualmente para detectar
errores de código, datos alterados y peticiones manipuladas.

Reglas:
1. hechos y tendencias tienen al menos una cita; los juicios, confianza;
2. el documento existe y pertenece al tema del informe;
3. las frases existen en ese documento, son contiguas, del mismo documento y no pasan del máximo;
4. el documento se recogió en la fecha de corte o antes;
5. la evidencia no está pendiente de revisión;
6. la cita coincide con el texto de las frases salvo espacios, mayúsculas y tipo de comillas;
7. anti-relleno: identificadores vacíos o mal formados y citas vacías, solo con signos o más
   cortas que el mínimo.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

SEGMENT_ID = re.compile(r"D([1-9][0-9]*)\.S([1-9][0-9]*)")
QUOTES = str.maketrans({c: '"' for c in "“”«»„‟"} | {c: "'" for c in "‘’‚‛"})

FACTUAL_KINDS = frozenset({"fact", "trend"})


@dataclass(frozen=True)
class DocumentFacts:
    id: int
    content: str
    retrieved_at: datetime
    topic_ids: frozenset[int]
    # idx → (inicio, fin) en `content`.
    segments: Mapping[int, tuple[int, int]]
    # Evidencia nueva de una señal aceptada que el analista aún no ha revisado (FR-015).
    pending_review: bool = False


@dataclass(frozen=True)
class CitationFacts:
    segment_ids: tuple[str, ...]
    quote: str


@dataclass(frozen=True)
class ClaimFacts:
    id: int
    kind: str
    confidence: str | None
    citations: tuple[CitationFacts, ...]


@dataclass(frozen=True)
class Rules:
    min_quote_chars: int = 20
    max_segments: int = 3


@dataclass(frozen=True)
class Failure:
    claim_id: int
    rule: str
    detail: str


def parse_segment_id(value: str) -> tuple[int, int] | None:
    """`D{doc}.S{n}` → (doc, n); cualquier otra forma → `None`."""
    match = SEGMENT_ID.fullmatch(value)
    return (int(match[1]), int(match[2])) if match else None


def normalize_quote(value: str) -> str:
    """Solo colapsa espacios, unifica comillas y pasa a minúsculas (`casefold`)."""
    return " ".join(value.translate(QUOTES).split()).casefold()


def _is_filler(quote: str, min_chars: int) -> bool:
    normalized = normalize_quote(quote)
    return len(normalized) < min_chars or not any(c.isalnum() for c in normalized)


def _check_citation(
    claim_id: int,
    citation: CitationFacts,
    *,
    topic_id: int,
    cutoff_at: datetime,
    documents: Mapping[int, DocumentFacts],
    rules: Rules,
) -> list[Failure]:
    def fail(rule: str, detail: str = "") -> list[Failure]:
        return [Failure(claim_id=claim_id, rule=rule, detail=detail)]

    if not citation.segment_ids:
        return fail("malformed_id")
    parsed = []
    for raw in citation.segment_ids:
        ref = parse_segment_id(raw)
        if ref is None:
            return fail("malformed_id", raw)
        parsed.append(ref)

    doc_ids = {doc_id for doc_id, _ in parsed}
    indexes = [idx for _, idx in parsed]
    if len(doc_ids) > 1 or indexes != list(range(indexes[0], indexes[0] + len(indexes))):
        return fail("not_contiguous", " ".join(citation.segment_ids))
    if len(parsed) > rules.max_segments:
        return fail("too_many_segments", str(len(parsed)))

    document = documents.get(parsed[0][0])
    if document is None:
        return fail("document_not_found", citation.segment_ids[0])
    missing = [
        raw
        for raw, (_, idx) in zip(citation.segment_ids, parsed, strict=True)
        if idx not in document.segments
    ]
    if missing:
        return fail("segment_not_found", missing[0])

    failures: list[Failure] = []
    if topic_id not in document.topic_ids:
        failures += fail("other_topic", f"D{document.id}")
    if document.retrieved_at > cutoff_at:
        failures += fail("after_cutoff", f"D{document.id}")
    if document.pending_review:
        failures += fail("unreviewed", f"D{document.id}")

    if _is_filler(citation.quote, rules.min_quote_chars):
        failures += fail("quote_too_short", " ".join(citation.segment_ids))
    else:
        start = document.segments[indexes[0]][0]
        end = document.segments[indexes[-1]][1]
        if normalize_quote(citation.quote) != normalize_quote(document.content[start:end]):
            failures += fail("quote_mismatch", " ".join(citation.segment_ids))
    return failures


def verify(
    *,
    topic_id: int,
    cutoff_at: datetime,
    claims: Sequence[ClaimFacts],
    documents: Mapping[int, DocumentFacts],
    rules: Rules,
) -> list[Failure]:
    failures: list[Failure] = []
    for claim in claims:
        if claim.kind in FACTUAL_KINDS and not claim.citations:
            failures.append(Failure(claim_id=claim.id, rule="missing_citation", detail=""))
        if claim.kind == "judgment" and not claim.confidence:
            failures.append(Failure(claim_id=claim.id, rule="missing_confidence", detail=""))
        if claim.kind not in FACTUAL_KINDS | {"judgment"}:
            failures.append(Failure(claim_id=claim.id, rule="invalid_kind", detail=claim.kind))
        for citation in claim.citations:
            failures += _check_citation(
                claim.id,
                citation,
                topic_id=topic_id,
                cutoff_at=cutoff_at,
                documents=documents,
                rules=rules,
            )
    return failures
