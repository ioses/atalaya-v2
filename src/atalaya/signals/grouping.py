"""Agrupación por mismo hecho con la comparación en dos pasos (T060, research.md §8).

Cada par candidato se evalúa una sola vez: primero las reglas y, si no lo resuelven, una llamada
`compare_documents`. El resultado queda en `document_pair_assessments`.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from atalaya.config import Purpose
from atalaya.db.models import (
    Document,
    DocumentPairAssessment,
    ModelCall,
    ModelCallOutcome,
    PairDecidedBy,
    PairOrigin,
)
from atalaya.llm.prompts import compare_documents
from atalaya.llm.prompts._documents import sent_segment_ids
from atalaya.llm.router import ModelRouter, ModelUnavailableError
from atalaya.llm.schemas import PairAssessment
from atalaya.signals.origins import DocView, OriginLink, apply_rules, effective_origin


def components(nodes: Iterable[int], edges: Iterable[tuple[int, int]]) -> list[set[int]]:
    """Componentes conexos: documentos unidos por pares del mismo hecho."""
    parent = {n: n for n in nodes}

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in edges:
        parent[find(a)] = find(b)
    groups: dict[int, set[int]] = {}
    for n in parent:
        groups.setdefault(find(n), set()).add(n)
    return list(groups.values())


def signal_to_join(options: Mapping[int, tuple[float, bool]]) -> int | None:
    """Señal a la que se une un documento: la más parecida entre las de resultado «sí»."""
    yes = [(similarity, signal_id) for signal_id, (similarity, same) in options.items() if same]
    if not yes:
        return None
    return max(yes, key=lambda item: (item[0], -item[1]))[1]


class PairEvaluator:
    def __init__(
        self,
        session: Session,
        router: ModelRouter,
        markers: Sequence[str],
        related_id: int,
        boilerplate: Mapping[int, set[str]] | None = None,
    ) -> None:
        self._session = session
        self._router = router
        self._markers = markers
        self._related_id = related_id
        self._boilerplate = boilerplate or {}

    def cached(self, a_id: int, b_id: int) -> DocumentPairAssessment | None:
        low, high = sorted((a_id, b_id))
        return self._session.scalar(
            select(DocumentPairAssessment).where(
                DocumentPairAssessment.document_a_id == low,
                DocumentPairAssessment.document_b_id == high,
            )
        )

    def assess(
        self,
        a: Document,
        b: Document,
        views: Mapping[int, DocView],
        similarity: float,
        *,
        allow_model: bool = True,
    ) -> DocumentPairAssessment | None:
        """Evalúa un par (o devuelve la evaluación guardada).

        Con `allow_model=False` solo se aplican las reglas: devuelve `None` si no lo resuelven.
        """
        existing = self.cached(a.id, b.id)
        if existing is not None:
            return existing
        first, second = sorted((a, b), key=lambda d: d.id)
        rule = apply_rules(views[first.id], views[second.id], self._markers, self._boilerplate)
        if rule is not None and rule.same_fact is not None:
            return self._save(
                first, second, similarity, rule.decided_by, rule.same_fact, rule.origin, rule.marker
            )
        if not allow_model:
            return None
        parsed, call_id = self._ask_model(first, second)
        if rule is not None:  # marcador de agencia: el origen lo fija la regla
            return self._save(
                first,
                second,
                similarity,
                rule.decided_by,
                parsed.same_fact,
                rule.origin,
                rule.marker,
                parsed,
                call_id,
            )
        return self._save(
            first,
            second,
            similarity,
            PairDecidedBy.MODEL,
            parsed.same_fact,
            PairOrigin(parsed.origin),
            None,
            parsed,
            call_id,
        )

    def _ask_model(self, a: Document, b: Document) -> tuple[PairAssessment, int]:
        result = self._router.structured(
            Purpose.COMPARE,
            system=compare_documents.SYSTEM,
            user=compare_documents.build_user(a, b),
            schema=PairAssessment,
            related_type="collection_run",
            related_id=self._related_id,
        )
        allowed = sent_segment_ids(a) | sent_segment_ids(b)
        cited = set(result.parsed.same_fact_segment_ids) | set(result.parsed.origin_segment_ids)
        if not cited <= allowed:
            call = self._session.get(ModelCall, result.model_call_id)
            if call is not None:
                call.outcome = ModelCallOutcome.ERROR
                call.error = "invalid_reference: frases que no pertenecen al par enviado"
                self._session.flush()
            raise ModelUnavailableError(
                "La comparación de documentos citó frases que no se enviaron (invalid_reference)."
            )
        return result.parsed, result.model_call_id

    def _save(
        self,
        a: Document,
        b: Document,
        similarity: float,
        decided_by: PairDecidedBy,
        same_fact: bool,
        origin: PairOrigin,
        marker: str | None,
        parsed: PairAssessment | None = None,
        call_id: int | None = None,
    ) -> DocumentPairAssessment:
        assessment = DocumentPairAssessment(
            document_a_id=a.id,
            document_b_id=b.id,
            similarity=similarity,
            decided_by=decided_by,
            same_fact=same_fact,
            origin=origin,
            marker=marker,
            same_fact_segment_ids=list(parsed.same_fact_segment_ids) if parsed else [],
            origin_segment_ids=list(parsed.origin_segment_ids) if parsed else [],
            model_call_id=call_id,
        )
        self._session.add(assessment)
        self._session.flush()
        return assessment


def origin_links(
    session: Session, doc_ids: Iterable[int], views: Mapping[int, DocView]
) -> list[OriginLink]:
    """Uniones de origen entre documentos, a partir de las evaluaciones guardadas."""
    ids = list(doc_ids)
    rows = session.scalars(
        select(DocumentPairAssessment).where(
            DocumentPairAssessment.document_a_id.in_(ids),
            DocumentPairAssessment.document_b_id.in_(ids),
        )
    )
    return [
        OriginLink(
            row.document_a_id,
            row.document_b_id,
            effective_origin(views[row.document_a_id], views[row.document_b_id], row.origin),
        )
        for row in rows
    ]
