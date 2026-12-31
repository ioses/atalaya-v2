"""Citas por identificador de frase y verificación de un informe guardado (T080, T081, T083).

- `build_citation` convierte los identificadores que llegan (del modelo o del analista) en una
  cita y copia el texto literal desde el contenido guardado (research.md §17). Nunca acepta un
  texto de cita de fuera. Lo que no se puede resolver se guarda tal cual para que el
  verificador lo muestre como fallo.
- `verify_report` carga en pocas consultas lo que el verificador necesita, lo ejecuta, registra
  la verificación y fija el estado del informe (`verified` o `blocked`), las palabras y la
  fuente dominante de las citas. Todo camino que crea o cambia afirmaciones pasa por aquí.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from atalaya.config import Settings
from atalaya.db.models import (
    Citation,
    Claim,
    Document,
    DocumentSegment,
    DocumentTopic,
    Report,
    ReportSnapshot,
    ReportStatus,
    Signal,
    SignalEvidence,
    SignalStatus,
    Source,
    VerificationRun,
)
from atalaya.reports.length import body_word_count
from atalaya.reports.verifier import (
    CitationFacts,
    ClaimFacts,
    DocumentFacts,
    Failure,
    Rules,
    parse_segment_id,
    verify,
)
from atalaya.topics.service import DOMINANCE_PERCENT


def rules_from(settings: Settings) -> Rules:
    return Rules(
        min_quote_chars=settings.min_quote_chars,
        max_segments=settings.max_segments_per_citation,
    )


def build_citation(session: Session, segment_ids: Iterable[str]) -> Citation:
    ids = [s.strip() for s in segment_ids]
    citation = Citation(segment_ids=ids, quote="")
    parsed = [parse_segment_id(s) for s in ids]
    if not parsed or any(p is None for p in parsed):
        return citation
    refs = [p for p in parsed if p is not None]
    doc_ids = {doc_id for doc_id, _ in refs}
    if len(doc_ids) != 1:
        return citation
    document = session.get(Document, refs[0][0])
    if document is None:
        return citation
    citation.document_id = document.id
    indexes = [idx for _, idx in refs]
    segments = {s.idx: s for s in document.segments}
    if indexes != list(range(indexes[0], indexes[0] + len(indexes))) or any(
        i not in segments for i in indexes
    ):
        return citation
    citation.first_segment_idx = indexes[0]
    citation.last_segment_idx = indexes[-1]
    citation.quote = document.content[
        segments[indexes[0]].start_char : segments[indexes[-1]].end_char
    ]
    return citation


def pending_review_documents(session: Session, topic_id: int) -> set[int]:
    """Documentos que son evidencia nueva, aún sin revisar, de una señal aceptada del tema."""
    return set(
        session.scalars(
            select(SignalEvidence.document_id)
            .join(Signal, Signal.id == SignalEvidence.signal_id)
            .where(
                Signal.topic_id == topic_id,
                Signal.status == SignalStatus.ACCEPTED,
                SignalEvidence.reviewed.is_(False),
            )
        )
    )


def _documents(session: Session, topic_id: int, doc_ids: set[int]) -> dict[int, DocumentFacts]:
    if not doc_ids:
        return {}
    docs = session.execute(
        select(Document.id, Document.content, Document.retrieved_at).where(Document.id.in_(doc_ids))
    ).all()
    topics: dict[int, set[int]] = defaultdict(set)
    for doc_id, t_id in session.execute(
        select(DocumentTopic.document_id, DocumentTopic.topic_id).where(
            DocumentTopic.document_id.in_(doc_ids)
        )
    ):
        topics[doc_id].add(t_id)
    segments: dict[int, dict[int, tuple[int, int]]] = defaultdict(dict)
    for seg in session.scalars(
        select(DocumentSegment).where(DocumentSegment.document_id.in_(doc_ids))
    ):
        segments[seg.document_id][seg.idx] = (seg.start_char, seg.end_char)
    pending = pending_review_documents(session, topic_id)
    return {
        doc_id: DocumentFacts(
            id=doc_id,
            content=content,
            retrieved_at=retrieved_at,
            topic_ids=frozenset(topics[doc_id]),
            segments=segments[doc_id],
            pending_review=doc_id in pending,
        )
        for doc_id, content, retrieved_at in docs
    }


def live_claims(report: Report) -> list[Claim]:
    return [c for c in report.claims if c.deleted_at is None]


def _citation_dominance(session: Session, claims: list[Claim]) -> dict[str, object] | None:
    doc_ids = [c.document_id for claim in claims for c in claim.citations if c.document_id]
    if not doc_ids:
        return None
    sources = dict(
        session.execute(
            select(Document.id, Source.name)
            .join(Source, Source.id == Document.source_id)
            .where(Document.id.in_(set(doc_ids)))
        ).all()
    )
    counts = Counter(sources[d] for d in doc_ids)
    name, count = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[0]
    if count * 100 <= DOMINANCE_PERCENT * len(doc_ids):
        return None
    return {"source": name, "percent": round(count * 100 / len(doc_ids))}


def verify_report(session: Session, report: Report, settings: Settings) -> list[Failure]:
    session.flush()
    session.refresh(report)
    claims = live_claims(report)
    doc_ids = {
        ref[0]
        for claim in claims
        for c in claim.citations
        for ref in (parse_segment_id(s) for s in c.segment_ids)
        if ref is not None
    }
    failures = verify(
        topic_id=report.topic_id,
        cutoff_at=report.cutoff_at,
        claims=[
            ClaimFacts(
                id=claim.id,
                kind=claim.kind.value,
                confidence=claim.confidence.value if claim.confidence else None,
                citations=tuple(
                    CitationFacts(segment_ids=tuple(c.segment_ids), quote=c.quote)
                    for c in claim.citations
                ),
            )
            for claim in claims
        ],
        documents=_documents(session, report.topic_id, doc_ids),
        rules=rules_from(settings),
    )
    session.add(
        VerificationRun(
            report_id=report.id,
            passed=not failures,
            failures=[
                {"claim_id": f.claim_id, "rule": f.rule, "detail": f.detail} for f in failures
            ],
        )
    )
    report.status = ReportStatus.BLOCKED if failures else ReportStatus.VERIFIED
    snapshot = session.get(ReportSnapshot, report.snapshot_id) if report.snapshot_id else None
    report.word_count = body_word_count(claims, snapshot.payload if snapshot else {})
    report.dominance_warning = {
        **(report.dominance_warning or {}),
        "citations": _citation_dominance(session, claims),
    }
    session.flush()
    return failures


def latest_failures(session: Session, report: Report) -> list[dict[str, object]]:
    run = session.scalar(
        select(VerificationRun)
        .where(VerificationRun.report_id == report.id)
        .order_by(VerificationRun.id.desc())
        .limit(1)
    )
    return list(run.failures) if run else []
