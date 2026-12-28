"""Recogida de las fuentes de un tema (T048; FR-004 a FR-010; research.md §4–§6, §17).

Por cada fuente: condiciones de uso confirmadas → conector (respetando robots.txt) → filtro de
relevancia → deduplicación por fuente y huella → documento con su procedencia y sus frases, en
la misma transacción. Las fuentes que fallan suman fallos seguidos; a los 3 pasan a degradadas.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta

import anthropic
import httpx
from sqlalchemy import exists, select, text
from sqlalchemy.orm import Session

from atalaya.config import Settings, load_thresholds
from atalaya.db.models import (
    Channel,
    CollectionKind,
    CollectionRun,
    CollectionRunSource,
    Document,
    DocumentSegment,
    DocumentTopic,
    LicenseStatus,
    PublishedStatus,
    RunSourceOutcome,
    SignalsStatus,
    Source,
    SourceStatus,
    Topic,
)
from atalaya.ingest.connectors.base import (
    USER_AGENT,
    Connector,
    ConnectorError,
    FetchResult,
    RawItem,
)
from atalaya.ingest.connectors.feed import FeedConnector
from atalaya.ingest.connectors.json_api import JsonApiConnector
from atalaya.ingest.relevance import Keyword, matching_keywords
from atalaya.ingest.robots import RobotsPolicy, RobotsUnavailable
from atalaya.ingest.segmentation import segment
from atalaya.llm.factory import build_router
from atalaya.llm.router import ModelUnavailableError
from atalaya.signals.embeddings import document_text, get_embedder
from atalaya.signals.service import SignalService

# Espacio de nombres del bloqueo consultivo de PostgreSQL: (LOCK_NAMESPACE, topic_id).
LOCK_NAMESPACE = 4201
FAILURES_TO_DEGRADE = 3
# Margen al reanudar desde la última recogida correcta; la deduplicación evita repetidos.
RESUME_OVERLAP = timedelta(days=1)
_WHITESPACE = re.compile(r"\s+")


class CollectionInProgress(Exception):
    """Ya hay una recogida en curso para este tema."""


def content_hash(content: str) -> str:
    return hashlib.sha256(_WHITESPACE.sub(" ", content).strip().encode("utf-8")).hexdigest()


class Collector:
    def __init__(
        self,
        session: Session,
        settings: Settings,
        http: httpx.Client,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        llm_client: anthropic.Anthropic | None = None,
    ) -> None:
        self._session = session
        self._settings = settings
        self._http = http
        self._clock = clock
        self._llm_client = llm_client

    def collect_topic(self, topic: Topic, kind: CollectionKind) -> CollectionRun:
        # Bloqueo de transacción: se libera solo al confirmar o deshacer, también si hay error.
        locked = self._session.execute(
            text("select pg_try_advisory_xact_lock(:ns, :topic)"),
            {"ns": LOCK_NAMESPACE, "topic": topic.id},
        ).scalar_one()
        if not locked:
            raise CollectionInProgress(topic.id)
        return self._collect(topic, kind)

    def _collect(self, topic: Topic, kind: CollectionKind) -> CollectionRun:
        session = self._session
        first_ever = not session.scalar(select(exists().where(CollectionRun.topic_id == topic.id)))
        run = CollectionRun(
            topic_id=topic.id,
            kind=CollectionKind.INITIAL if first_ever else kind,
            started_at=self._clock(),
        )
        session.add(run)
        session.flush()

        robots = RobotsPolicy(self._http, user_agent=USER_AGENT)
        connectors: dict[Channel, Connector] = {
            Channel.RSS: FeedConnector(self._http, robots),
            Channel.API: JsonApiConnector(self._http, robots),
        }
        keywords = [Keyword(k.term, k.language) for k in topic.keywords]

        for source in topic.sources:
            run.sources.append(self._collect_source(run, topic, source, connectors, keywords))
            session.flush()

        # Los documentos ya recogidos se conservan pase lo que pase con la propuesta de señales;
        # el motivo de que no haya señales queda visible en la recogida.
        run.signals_status, run.signals_error = self._signals_step(topic, run)
        run.finished_at = self._clock()
        session.flush()
        return run

    def _since(self, topic: Topic, source: Source) -> datetime:
        last_ok = self._session.scalar(
            select(CollectionRun.started_at)
            .join(CollectionRunSource, CollectionRunSource.run_id == CollectionRun.id)
            .where(
                CollectionRun.topic_id == topic.id,
                CollectionRunSource.source_id == source.id,
                CollectionRunSource.outcome == RunSourceOutcome.OK,
            )
            .order_by(CollectionRun.started_at.desc())
            .limit(1)
        )
        full_window = self._clock() - timedelta(days=topic.initial_window_days)
        if last_ok is None or topic.updated_at > last_ok or source.updated_at > last_ok:
            # Primera recogida, o el tema (periodo, palabras clave, fuentes) o la fuente (URL,
            # filtro) cambió después de la última: se revisa de nuevo todo el periodo inicial
            # con la configuración actual.
            return full_window
        return last_ok - RESUME_OVERLAP

    def _collect_source(
        self,
        run: CollectionRun,
        topic: Topic,
        source: Source,
        connectors: Mapping[Channel, Connector],
        keywords: list[Keyword],
    ) -> CollectionRunSource:
        record = CollectionRunSource(
            source_id=source.id,
            outcome=RunSourceOutcome.OK,
            saved=0,
            discarded_irrelevant=0,
            discarded_duplicate=0,
            blocked_robots=0,
        )
        if source.tos_confirmed_at is None:
            record.outcome = RunSourceOutcome.BLOCKED_TOS
            return record

        first_time = self._is_first_time(topic, source)
        try:
            result: FetchResult = connectors[source.channel].fetch(
                source, self._since(topic, source)
            )
        except (ConnectorError, RobotsUnavailable) as exc:
            record.outcome = RunSourceOutcome.FAILED
            record.error = str(exc)
            source.consecutive_failures += 1
            if source.consecutive_failures >= FAILURES_TO_DEGRADE:
                source.status = SourceStatus.DEGRADED
            return record

        source.consecutive_failures = 0
        source.status = SourceStatus.ACTIVE
        if first_time and result.oldest_available_at is not None:
            source.oldest_available_at = result.oldest_available_at
        record.blocked_robots = result.blocked_by_robots

        for item in result.items:
            matched = matching_keywords(f"{item.title}\n{item.content}", keywords, item.language)
            if not matched:
                record.discarded_irrelevant += 1
                continue
            if self._store(run, topic, source, item, matched):
                record.saved += 1
            else:
                record.discarded_duplicate += 1
        return record

    def _is_first_time(self, topic: Topic, source: Source) -> bool:
        return not self._session.scalar(
            select(
                exists()
                .where(CollectionRunSource.source_id == source.id)
                .where(CollectionRunSource.outcome == RunSourceOutcome.OK)
                .where(CollectionRunSource.run_id == CollectionRun.id)
                .where(CollectionRun.topic_id == topic.id)
            )
        )

    def _store(
        self, run: CollectionRun, topic: Topic, source: Source, item: RawItem, matched: list[str]
    ) -> bool:
        """Guarda el documento; False si ya existía (solo se vincula al tema si hacía falta)."""
        session = self._session
        digest = content_hash(item.content)
        existing = session.scalars(
            select(Document).where(Document.source_id == source.id, Document.content_hash == digest)
        ).first()
        if existing is not None:
            if session.get(DocumentTopic, (existing.id, topic.id)) is None:
                session.add(
                    DocumentTopic(
                        document_id=existing.id, topic_id=topic.id, matched_keywords=matched
                    )
                )
            return False

        document = Document(
            source_id=source.id,
            url=item.url,
            title=item.title,
            content=item.content,
            content_hash=digest,
            language=item.language,
            published_status=PublishedStatus.KNOWN
            if item.published_at
            else PublishedStatus.UNKNOWN,
            published_at=item.published_at,
            license_status=source.license_status,
            license=source.license if source.license_status == LicenseStatus.KNOWN else None,
            retrieved_at=self._clock(),
            run_id=run.id,
        )
        # Embedding local para agrupar por hecho y detectar orígenes comunes (research.md §7).
        document.embedding = get_embedder().embed([document_text(item.title, item.content)])[0]
        document.segments = [
            DocumentSegment(idx=span.index, start_char=span.start, end_char=span.end)
            for span in segment(item.content, item.language)
        ]
        session.add(document)
        session.flush()
        session.add(
            DocumentTopic(document_id=document.id, topic_id=topic.id, matched_keywords=matched)
        )
        return True

    def _signals_step(self, topic: Topic, run: CollectionRun) -> tuple[SignalsStatus, str | None]:
        thresholds = load_thresholds(self._settings.config_dir / "thresholds.toml")
        if thresholds is None:
            return SignalsStatus.SKIPPED_UNCALIBRATED, None
        try:
            router = build_router(self._session, self._settings, self._llm_client)
        except ModelUnavailableError as exc:
            return SignalsStatus.SKIPPED_MODEL_UNAVAILABLE, str(exc)
        outcome = SignalService(self._session, self._settings, self._clock()).propose(
            topic, run, thresholds, router
        )
        return outcome.status, outcome.error
