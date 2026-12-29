"""Señales: propuesta tras la recogida y decisiones del analista (T062; FR-012 a FR-017a;
data-model.md §3; research.md §8 y §9).

Tras cada recogida se consideran todos los documentos del tema que aún no están en una señal
(también los de recogidas anteriores):
1. cada uno se compara con el documento más parecido de cada señal existente; si es el mismo
   hecho, se une a ella como evidencia;
2. los demás se agrupan por pares del mismo hecho y cada grupo es una candidata;
3. el ranking elige como mucho 10 y el modelo redacta cada una.
Si el modelo falla, no se crea ninguna señal nueva en esa recogida (los documentos y las
evaluaciones de pares ya hechas se conservan).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from atalaya.config import Purpose, Settings, Thresholds
from atalaya.db.models import (
    AuthoredBy,
    CollectionRun,
    Document,
    DocumentPairAssessment,
    DocumentTopic,
    ModelCall,
    ModelCallOutcome,
    OriginGroup,
    OriginGroupKind,
    PairDecidedBy,
    PairOrigin,
    Signal,
    SignalEvidence,
    SignalsStatus,
    SignalStatus,
    Steep,
    Topic,
)
from atalaya.i18n import N_, Message
from atalaya.llm.prompts import propose_signals
from atalaya.llm.prompts._documents import sent_segment_ids
from atalaya.llm.router import ModelRouter, ModelUnavailableError
from atalaya.llm.schemas import SignalProposal
from atalaya.signals.grouping import PairEvaluator, components, origin_links, signal_to_join
from atalaya.signals.origins import DocView, boilerplate_sentences, count_origins, is_candidate
from atalaya.signals.ranking import Candidate, novelty, relevance
from atalaya.signals.ranking import select as select_candidates


class InvalidSignal(ValueError):
    """Datos del analista no válidos; `errors` va campo a campo."""

    def __init__(self, errors: dict[str, Message]) -> None:
        super().__init__(errors)
        self.errors = errors


@dataclass
class ProposalOutcome:
    status: SignalsStatus
    error: str | None = None
    created: list[Signal] = field(default_factory=list)


@dataclass(frozen=True)
class _TopicDocs:
    docs: list[Document]
    views: dict[int, DocView]
    index: dict[int, int]
    similarity: np.ndarray
    matched: dict[int, set[str]]


def _view(document: Document) -> DocView:
    sentences = tuple(document.content[s.start_char : s.end_char] for s in document.segments)
    return DocView(
        id=document.id,
        source_id=document.source_id,
        url=document.url,
        sentences=sentences,
        date=document.published_at or document.retrieved_at,
    )


def _load(session: Session, topic: Topic) -> _TopicDocs:
    rows = session.execute(
        select(Document, DocumentTopic.matched_keywords)
        .join(DocumentTopic, DocumentTopic.document_id == Document.id)
        .where(DocumentTopic.topic_id == topic.id, Document.embedding.is_not(None))
        .order_by(Document.id)
    ).all()
    docs = [row[0] for row in rows]
    vectors = np.array([np.asarray(d.embedding, dtype=float) for d in docs]).reshape(len(docs), -1)
    return _TopicDocs(
        docs=docs,
        views={d.id: _view(d) for d in docs},
        index={d.id: i for i, d in enumerate(docs)},
        similarity=vectors @ vectors.T if len(docs) else np.zeros((0, 0)),
        matched={row[0].id: set(row[1]) for row in rows},
    )


def _centroid(docs: Sequence[Document]) -> list[float]:
    vectors = np.array([np.asarray(d.embedding, dtype=float) for d in docs])
    mean = vectors.mean(axis=0)
    norm = float(np.linalg.norm(mean))
    return [float(x) for x in (mean / norm if norm else mean)]


def _credibility_note(independent: int, undetermined: int) -> str:
    return (
        f"Orígenes independientes: {independent} (indeterminados, contados como uno: "
        f"{undetermined})."
    )


class SignalService:
    def __init__(self, session: Session, settings: Settings, clock: datetime | None = None):
        self._session = session
        self._settings = settings
        self._now = clock or datetime.now(UTC)

    # --- Propuesta tras la recogida -------------------------------------------------------

    def propose(
        self, topic: Topic, run: CollectionRun, thresholds: Thresholds, router: ModelRouter
    ) -> ProposalOutcome:
        session = self._session
        data = _load(session, topic)
        # Plantilla de cada fuente, calculada con sus documentos del tema.
        evaluator = PairEvaluator(
            session,
            router,
            self._settings.agency_markers,
            run.id,
            boilerplate_sentences(data.views.values()),
        )
        signals = list(
            session.scalars(select(Signal).where(Signal.topic_id == topic.id).order_by(Signal.id))
        )
        member_of = {e.document_id: s for s in signals for e in s.evidence}
        pending = [d for d in data.docs if d.id not in member_of]

        try:
            joined = self._join_existing(pending, signals, data, thresholds, evaluator)
            rest = [d for d in pending if d.id not in joined]
            groups = self._group(rest, data, thresholds, evaluator)
            chosen = self._rank(topic, groups, signals, data)
            if not chosen:
                return ProposalOutcome(SignalsStatus.SKIPPED_NO_CANDIDATES)
            drafts = [
                (candidate, weak, self._draft(topic, candidate, data, router, run))
                for candidate, weak in chosen
            ]
        except ModelUnavailableError as exc:
            return ProposalOutcome(SignalsStatus.SKIPPED_MODEL_UNAVAILABLE, str(exc))

        created = [
            self._create_proposed(topic, run, candidate, weak, draft, call_id, data)
            for candidate, weak, (draft, call_id) in drafts
            if draft is not None
        ]
        rejected = sum(1 for _, _, (draft, _) in drafts if draft is None)
        note = (
            f"{rejected} propuesta rechazada{'s' if rejected != 1 else ''}: citaba frases que no "
            "son de los documentos de la señal (principio I)."
            if rejected
            else None
        )
        return ProposalOutcome(SignalsStatus.PROPOSED, note, created=created)

    def _sim(self, data: _TopicDocs, a: int, b: int) -> float:
        return float(data.similarity[data.index[a], data.index[b]])

    def _join_existing(
        self,
        pending: Sequence[Document],
        signals: Sequence[Signal],
        data: _TopicDocs,
        thresholds: Thresholds,
        evaluator: PairEvaluator,
    ) -> set[int]:
        joined: set[int] = set()
        by_id = {d.id: d for d in data.docs}
        for doc in pending:
            options: dict[int, tuple[float, bool]] = {}
            for signal in signals:
                members = [e.document_id for e in signal.evidence if e.document_id in by_id]
                if not members:
                    continue
                nearest = max(members, key=lambda m: self._sim(data, doc.id, m))
                similarity = self._sim(data, doc.id, nearest)
                if not is_candidate(
                    similarity, data.views[doc.id], data.views[nearest], thresholds
                ):
                    continue
                assessment = evaluator.assess(doc, by_id[nearest], data.views, similarity)
                if assessment is not None:
                    options[signal.id] = (similarity, assessment.same_fact)
            target = signal_to_join(options)
            if target is not None:
                signal = next(s for s in signals if s.id == target)
                self._add_evidence(signal, doc, data)
                joined.add(doc.id)
        return joined

    def _group(
        self,
        rest: Sequence[Document],
        data: _TopicDocs,
        thresholds: Thresholds,
        evaluator: PairEvaluator,
    ) -> list[list[Document]]:
        edges: list[tuple[int, int]] = []
        for i, a in enumerate(rest):
            for b in rest[i + 1 :]:
                similarity = self._sim(data, a.id, b.id)
                if not is_candidate(similarity, data.views[a.id], data.views[b.id], thresholds):
                    continue
                assessment = evaluator.assess(a, b, data.views, similarity)
                if assessment is not None and assessment.same_fact:
                    edges.append((a.id, b.id))
        by_id = {d.id: d for d in rest}
        groups = [
            sorted((by_id[i] for i in group), key=lambda d: d.id)
            for group in components([d.id for d in rest], edges)
        ]
        # Dentro de un grupo, los pares que no eran candidatos solo pasan por las reglas: el
        # modelo no se llama, y sin regla cuentan como orígenes distintos si las fuentes lo son.
        for group in groups:
            for i, a in enumerate(group):
                for b in group[i + 1 :]:
                    evaluator.assess(
                        a, b, data.views, self._sim(data, a.id, b.id), allow_model=False
                    )
        return groups

    def _origins(self, docs: Sequence[Document], data: _TopicDocs) -> tuple[int, int]:
        ids = [d.id for d in docs]
        return count_origins(
            [data.views[i] for i in ids], origin_links(self._session, ids, data.views)
        )

    def _rank(
        self,
        topic: Topic,
        groups: Sequence[list[Document]],
        signals: Sequence[Signal],
        data: _TopicDocs,
    ) -> list[tuple[Candidate, bool]]:
        existing = [list(s.centroid) for s in signals if s.centroid is not None]
        total = len(topic.keywords)
        candidates = []
        for group in groups:
            matched = set().union(*(data.matched[d.id] for d in group))
            candidates.append(
                Candidate(
                    key=group[0].id,
                    doc_ids=tuple(d.id for d in group),
                    relevance=relevance(matched, total),
                    novelty=novelty(_centroid(group), existing),
                    origins=self._origins(group, data)[0],
                )
            )
        return select_candidates(candidates)

    def _draft(
        self,
        topic: Topic,
        candidate: Candidate,
        data: _TopicDocs,
        router: ModelRouter,
        run: CollectionRun,
    ) -> tuple[SignalProposal | None, int]:
        """Redacción del modelo, o `None` si cita frases ajenas a los documentos enviados."""
        docs = [d for d in data.docs if d.id in candidate.doc_ids]
        independent, undetermined = self._origins(docs, data)
        result = router.structured(
            Purpose.SIGNALS,
            system=propose_signals.SYSTEM,
            user=propose_signals.build_user(topic, docs, independent, undetermined),
            schema=SignalProposal,
            related_type="collection_run",
            related_id=run.id,
        )
        allowed = set().union(*(sent_segment_ids(d) for d in propose_signals.shown_documents(docs)))
        cited = set(result.parsed.title_segment_ids) | set(result.parsed.justification_segment_ids)
        if not cited <= allowed:
            call = self._session.get(ModelCall, result.model_call_id)
            if call is not None:
                call.outcome = ModelCallOutcome.ERROR
                call.error = (
                    "invalid_reference: la propuesta cita frases que no son de los documentos "
                    f"de la señal ({', '.join(sorted(cited - allowed))})"
                )
                self._session.flush()
            return None, result.model_call_id
        return result.parsed, result.model_call_id

    def _create_proposed(
        self,
        topic: Topic,
        run: CollectionRun,
        candidate: Candidate,
        weak: bool,
        draft: SignalProposal,
        call_id: int,
        data: _TopicDocs,
    ) -> Signal:
        docs = [d for d in data.docs if d.id in candidate.doc_ids]
        independent, undetermined = self._origins(docs, data)
        secondary = [s for s in dict.fromkeys(draft.steep_secondary) if s != draft.steep_primary]
        signal = Signal(
            topic_id=topic.id,
            title=draft.title,
            title_segment_ids=list(draft.title_segment_ids),
            summary=draft.summary,
            justification=draft.justification,
            justification_segment_ids=list(draft.justification_segment_ids),
            steep_primary=Steep(draft.steep_primary),
            steep_secondary=secondary,
            steep_tie=draft.steep_tie,
            credibility=draft.credibility,
            credibility_justification=(
                f"{_credibility_note(independent, undetermined)} {draft.credibility_justification}"
            ),
            independent_origins=independent,
            undetermined_origins=undetermined,
            relevance=candidate.relevance,
            novelty=candidate.novelty,
            weak_candidate=weak,
            authored_by=AuthoredBy.SYSTEM,
            status=SignalStatus.PROPOSED,
            proposed_in_run_id=run.id,
            model_call_id=call_id,
            centroid=_centroid(docs),
        )
        signal.evidence = [
            SignalEvidence(document_id=d.id, added_at=self._now, reviewed=True) for d in docs
        ]
        self._session.add(signal)
        self._session.flush()
        self._assign_origin_groups(docs, data)
        return signal

    def _add_evidence(self, signal: Signal, doc: Document, data: _TopicDocs) -> None:
        """FR-015: la evidencia nueva no cambia la decisión del analista."""
        reviewed = signal.status == SignalStatus.PROPOSED
        signal.evidence.append(
            SignalEvidence(document_id=doc.id, added_at=self._now, reviewed=reviewed)
        )
        if signal.status == SignalStatus.ACCEPTED:
            signal.needs_review = True
        if signal.status != SignalStatus.PROPOSED:
            signal.new_evidence_since_decision += 1
        by_id = {d.id: d for d in data.docs}
        docs = [by_id[e.document_id] for e in signal.evidence if e.document_id in by_id]
        signal.independent_origins, signal.undetermined_origins = self._origins(docs, data)
        signal.centroid = _centroid(docs)
        self._session.flush()
        self._assign_origin_groups(docs, data)

    def _assign_origin_groups(self, docs: Sequence[Document], data: _TopicDocs) -> None:
        """Guarda en cada documento su grupo de origen dentro de la señal (data-model §2)."""
        ids = [d.id for d in docs]
        links = origin_links(self._session, ids, data.views)
        joined = [(link.a, link.b) for link in links if link.origin != PairOrigin.INDEPENDENT]
        by_source: dict[int, int] = {}
        for d in docs:
            if d.source_id in by_source:
                joined.append((d.id, by_source[d.source_id]))
            by_source.setdefault(d.source_id, d.id)
        rows = self._session.scalars(
            select(DocumentPairAssessment).where(
                DocumentPairAssessment.document_a_id.in_(ids),
                DocumentPairAssessment.document_b_id.in_(ids),
            )
        ).all()
        for group in components(ids, joined):
            inside = [r for r in rows if r.document_a_id in group and r.document_b_id in group]
            kind, marker = OriginGroupKind.SINGLE, None
            if any(r.origin == PairOrigin.UNKNOWN for r in inside):
                kind = OriginGroupKind.UNDETERMINED
            elif agency := [r for r in inside if r.decided_by == PairDecidedBy.RULE_AGENCY]:
                kind, marker = OriginGroupKind.AGENCY, agency[0].marker
            elif canonical := [r for r in inside if r.decided_by == PairDecidedBy.RULE_CANONICAL]:
                kind, marker = OriginGroupKind.CANONICAL, canonical[0].marker
            elif any(r.decided_by == PairDecidedBy.RULE_NEAR_DUPLICATE for r in inside):
                kind = OriginGroupKind.NEAR_DUPLICATE
            origin_group = OriginGroup(kind=kind, marker=marker)
            self._session.add(origin_group)
            self._session.flush()
            for d in docs:
                if d.id in group:
                    d.origin_group_id = origin_group.id
        self._session.flush()

    # --- Decisiones del analista ------------------------------------------------------------

    @staticmethod
    def _credibility(raw: str | None) -> int | None:
        if raw is None or not raw.strip():
            return None
        try:
            value = int(raw)
        except ValueError:
            raise InvalidSignal(
                {"credibility": Message(N_("La credibilidad va de 1 a 6."))}
            ) from None
        if not 1 <= value <= 6:
            raise InvalidSignal({"credibility": Message(N_("La credibilidad va de 1 a 6."))})
        return value

    def _apply_credibility(
        self, signal: Signal, credibility: str | None, justification: str | None
    ) -> None:
        """FR-017b: cambiar la credibilidad exige una justificación del analista, que sustituye
        a la del modelo y queda marcada como suya. No modifica nada si la validación falla."""
        value = self._credibility(credibility)
        text = (justification or "").strip()
        if value is not None and value != signal.credibility and not text:
            raise InvalidSignal(
                {
                    "credibility_justification": Message(
                        N_("Explica por qué cambias la credibilidad.")
                    )
                }
            )
        if value is not None:
            signal.credibility = value
        if text:
            signal.credibility_justification = text
            signal.credibility_justification_by = AuthoredBy.ANALYST

    def accept(
        self, signal: Signal, credibility: str | None, justification: str | None = None
    ) -> None:
        self._apply_credibility(signal, credibility, justification)
        signal.status = SignalStatus.ACCEPTED
        signal.decided_at = self._now
        signal.new_evidence_since_decision = 0
        self._session.flush()

    def discard(self, signal: Signal) -> None:
        signal.status = SignalStatus.DISCARDED
        signal.needs_review = False
        signal.decided_at = self._now
        signal.new_evidence_since_decision = 0
        self._session.flush()

    def correct_credibility(
        self, signal: Signal, credibility: str | None, justification: str | None
    ) -> None:
        """Corrige la credibilidad de una señal ya aceptada (FR-017, FR-017b)."""
        if signal.status != SignalStatus.ACCEPTED:
            raise InvalidSignal(
                {
                    "credibility": Message(
                        N_("Solo se corrige la credibilidad de señales aceptadas.")
                    )
                }
            )
        if self._credibility(credibility) is None:
            raise InvalidSignal({"credibility": Message(N_("La credibilidad va de 1 a 6."))})
        if not (justification or "").strip():
            raise InvalidSignal(
                {
                    "credibility_justification": Message(
                        N_("Explica por qué cambias la credibilidad.")
                    )
                }
            )
        self._apply_credibility(signal, credibility, justification)
        signal.decided_at = self._now
        self._session.flush()

    def review(
        self,
        signal: Signal,
        action: str,
        credibility: str | None,
        justification: str | None = None,
    ) -> None:
        if action == "confirm":
            self._apply_credibility(signal, credibility, justification)
            for evidence in signal.evidence:
                evidence.reviewed = True
            signal.needs_review = False
            signal.decided_at = self._now
            signal.new_evidence_since_decision = 0
            self._session.flush()
        elif action == "discard":
            self.discard(signal)
        else:
            raise InvalidSignal({"action": Message(N_("Acción de revisión no válida."))})

    def create_by_analyst(
        self,
        topic: Topic,
        *,
        title: str,
        summary: str,
        justification: str,
        steep_primary: str,
        credibility: str,
        document_ids: Sequence[int],
    ) -> Signal:
        errors: dict[str, Message] = {}
        if not title.strip():
            errors["title"] = Message(N_("El título es obligatorio."))
        if not summary.strip():
            errors["summary"] = Message(N_("El resumen es obligatorio."))
        if not justification.strip():
            errors["justification"] = Message(N_("La justificación es obligatoria."))
        if steep_primary not in {s.value for s in Steep}:
            errors["steep_primary"] = Message(N_("Elige una dimensión STEEP+."))
        try:
            value = self._credibility(credibility)
        except InvalidSignal as exc:
            errors.update(exc.errors)
            value = None
        if value is None and "credibility" not in errors:
            errors["credibility"] = Message(N_("La credibilidad va de 1 a 6."))
        docs = list(
            self._session.scalars(
                select(Document)
                .join(DocumentTopic, DocumentTopic.document_id == Document.id)
                .where(DocumentTopic.topic_id == topic.id, Document.id.in_(document_ids))
            )
        )
        if not docs or len(docs) != len(set(document_ids)):
            errors["document_ids"] = Message(
                N_("Elige al menos un documento recogido de este tema.")
            )
        if errors or value is None:
            raise InvalidSignal(errors)
        views = {d.id: _view(d) for d in docs}
        independent, undetermined = count_origins(
            list(views.values()), origin_links(self._session, list(views), views)
        )
        signal = Signal(
            topic_id=topic.id,
            title=title.strip(),
            summary=summary.strip(),
            justification=justification.strip(),
            steep_primary=Steep(steep_primary),
            steep_secondary=[],
            credibility=value,
            credibility_justification=_credibility_note(independent, undetermined),
            independent_origins=independent,
            undetermined_origins=undetermined,
            authored_by=AuthoredBy.ANALYST,
            status=SignalStatus.ACCEPTED,
            decided_at=self._now,
            centroid=_centroid(docs) if all(d.embedding is not None for d in docs) else None,
        )
        signal.evidence = [
            SignalEvidence(document_id=d.id, added_at=self._now, reviewed=True) for d in docs
        ]
        self._session.add(signal)
        self._session.flush()
        return signal
