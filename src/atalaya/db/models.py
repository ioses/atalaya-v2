"""Modelos SQLAlchemy (data-model.md). Cada tabla nueva llega con su migración de Alembic."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import Enum as PyEnum
from enum import StrEnum

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    ARRAY,
    CHAR,
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    Table,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from atalaya.config import Purpose


class Base(DeclarativeBase):
    pass


def pg_enum(enum_cls: type[PyEnum], name: str) -> Enum:
    """Tipo enum de PostgreSQL que guarda los valores (no los nombres) del enum de Python."""
    return Enum(enum_cls, name=name, values_callable=lambda e: [m.value for m in e])


class TimestampedTable:
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class ModelCallOutcome(StrEnum):
    OK = "ok"
    ERROR = "error"
    REFUSAL = "refusal"
    MAX_TOKENS = "max_tokens"


class ModelCall(TimestampedTable, Base):
    """Registro de uso de modelos (data-model.md §6). Nunca guarda prompts ni contenido."""

    __tablename__ = "model_calls"

    provider: Mapped[str] = mapped_column(Text, nullable=False)
    model: Mapped[str] = mapped_column(Text, nullable=False)
    purpose: Mapped[Purpose] = mapped_column(pg_enum(Purpose, "model_call_purpose"), nullable=False)
    effort: Mapped[str] = mapped_column(Text, nullable=False)
    input_tokens: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    estimated_cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    related_type: Mapped[str] = mapped_column(Text, nullable=False)
    related_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    outcome: Mapped[ModelCallOutcome] = mapped_column(
        pg_enum(ModelCallOutcome, "model_call_outcome"), nullable=False
    )
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


# --- Temas y fuentes (Historia 1; data-model.md §1) ---------------------------------------


class Channel(StrEnum):
    RSS = "rss"
    API = "api"


class LicenseStatus(StrEnum):
    KNOWN = "known"
    UNKNOWN = "unknown"


class Reliability(StrEnum):
    """Fiabilidad de la fuente, escala Admiralty/OTAN (A–F)."""

    A = "A"
    B = "B"
    C = "C"
    D = "D"
    E = "E"
    F = "F"


class SourceStatus(StrEnum):
    ACTIVE = "active"
    DEGRADED = "degraded"


topic_sources = Table(
    "topic_sources",
    Base.metadata,
    Column("topic_id", BigInteger, ForeignKey("topics.id", ondelete="CASCADE"), primary_key=True),
    Column(
        "source_id", BigInteger, ForeignKey("sources.id", ondelete="RESTRICT"), primary_key=True
    ),
)


class Topic(TimestampedTable, Base):
    __tablename__ = "topics"
    __table_args__ = (
        CheckConstraint(
            "initial_window_days BETWEEN 1 AND 365", name="ck_topics_initial_window_days"
        ),
    )

    name: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    regions: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, server_default="{}")
    horizon_year: Mapped[int] = mapped_column(Integer, nullable=False)
    initial_window_days: Mapped[int] = mapped_column(Integer, nullable=False, server_default="30")

    keywords: Mapped[list[TopicKeyword]] = relationship(
        back_populates="topic", cascade="all, delete-orphan", order_by="TopicKeyword.id"
    )
    sources: Mapped[list[Source]] = relationship(
        secondary=topic_sources, back_populates="topics", order_by="Source.name"
    )


class TopicKeyword(TimestampedTable, Base):
    __tablename__ = "topic_keywords"
    __table_args__ = (
        Index(
            "uq_topic_keywords_topic_language_term",
            "topic_id",
            "language",
            func.lower(text("term")),
            unique=True,
        ),
    )

    topic_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("topics.id", ondelete="CASCADE"), nullable=False
    )
    term: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(Text, nullable=False)

    topic: Mapped[Topic] = relationship(back_populates="keywords")


class Source(TimestampedTable, Base):
    __tablename__ = "sources"
    __table_args__ = (
        CheckConstraint(
            "channel <> 'api' OR api_mapping IS NOT NULL", name="ck_sources_api_mapping"
        ),
        CheckConstraint(
            "(license_status = 'known' AND license IS NOT NULL AND license <> '')"
            " OR (license_status = 'unknown' AND license IS NULL)",
            name="ck_sources_license",
        ),
        CheckConstraint("consecutive_failures >= 0", name="ck_sources_consecutive_failures"),
    )

    name: Mapped[str] = mapped_column(Text, nullable=False)
    homepage_url: Mapped[str] = mapped_column(Text, nullable=False)
    channel: Mapped[Channel] = mapped_column(pg_enum(Channel, "source_channel"), nullable=False)
    channel_url: Mapped[str] = mapped_column(Text, nullable=False)
    api_mapping: Mapped[dict[str, str] | None] = mapped_column(JSONB, nullable=True)
    language: Mapped[str] = mapped_column(Text, nullable=False)
    license_status: Mapped[LicenseStatus] = mapped_column(
        pg_enum(LicenseStatus, "license_status"), nullable=False
    )
    license: Mapped[str | None] = mapped_column(Text, nullable=True)
    reliability: Mapped[Reliability] = mapped_column(
        pg_enum(Reliability, "source_reliability"), nullable=False
    )
    tos_confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    status: Mapped[SourceStatus] = mapped_column(
        pg_enum(SourceStatus, "source_status"), nullable=False, server_default="active"
    )
    consecutive_failures: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    oldest_available_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    topics: Mapped[list[Topic]] = relationship(
        secondary=topic_sources, back_populates="sources", order_by="Topic.name"
    )


# --- Recogida y documentos (Historia 2; data-model.md §2) ---------------------------------


class CollectionKind(StrEnum):
    PERIODIC = "periodic"
    MANUAL = "manual"
    INITIAL = "initial"


class SignalsStatus(StrEnum):
    PROPOSED = "proposed"
    SKIPPED_MODEL_UNAVAILABLE = "skipped_model_unavailable"
    SKIPPED_NO_CANDIDATES = "skipped_no_candidates"
    SKIPPED_UNCALIBRATED = "skipped_uncalibrated"


class RunSourceOutcome(StrEnum):
    OK = "ok"
    FAILED = "failed"
    BLOCKED_TOS = "blocked_tos"


class PublishedStatus(StrEnum):
    KNOWN = "known"
    UNKNOWN = "unknown"


class OriginGroupKind(StrEnum):
    SINGLE = "single"
    AGENCY = "agency"
    NEAR_DUPLICATE = "near_duplicate"
    CANONICAL = "canonical"
    UNDETERMINED = "undetermined"


class CollectionRun(TimestampedTable, Base):
    __tablename__ = "collection_runs"

    topic_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("topics.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[CollectionKind] = mapped_column(
        pg_enum(CollectionKind, "collection_kind"), nullable=False
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Vacío solo mientras la recogida está en curso.
    signals_status: Mapped[SignalsStatus | None] = mapped_column(
        pg_enum(SignalsStatus, "signals_status"), nullable=True
    )
    signals_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    topic: Mapped[Topic] = relationship()
    sources: Mapped[list[CollectionRunSource]] = relationship(
        back_populates="run", cascade="all, delete-orphan", order_by="CollectionRunSource.id"
    )


class CollectionRunSource(TimestampedTable, Base):
    __tablename__ = "collection_run_sources"
    __table_args__ = (
        CheckConstraint(
            "outcome <> 'failed' OR error IS NOT NULL", name="ck_collection_run_sources_error"
        ),
    )

    run_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("collection_runs.id", ondelete="CASCADE"), nullable=False
    )
    source_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("sources.id", ondelete="CASCADE"), nullable=False
    )
    outcome: Mapped[RunSourceOutcome] = mapped_column(
        pg_enum(RunSourceOutcome, "run_source_outcome"), nullable=False
    )
    saved: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    discarded_irrelevant: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    discarded_duplicate: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    blocked_robots: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    error: Mapped[str | None] = mapped_column(Text, nullable=True)

    run: Mapped[CollectionRun] = relationship(back_populates="sources")
    source: Mapped[Source] = relationship()


class OriginGroup(TimestampedTable, Base):
    __tablename__ = "origin_groups"

    kind: Mapped[OriginGroupKind] = mapped_column(
        pg_enum(OriginGroupKind, "origin_group_kind"), nullable=False
    )
    marker: Mapped[str | None] = mapped_column(Text, nullable=True)


class Document(TimestampedTable, Base):
    """Evidencia: contenido original tal como se recogió. Inmutable salvo embedding y origen."""

    __tablename__ = "documents"
    __table_args__ = (
        UniqueConstraint("source_id", "content_hash", name="uq_documents_source_hash"),
        CheckConstraint(
            "(published_status = 'known' AND published_at IS NOT NULL)"
            " OR (published_status = 'unknown' AND published_at IS NULL)",
            name="ck_documents_published",
        ),
        CheckConstraint(
            "(license_status = 'known' AND license IS NOT NULL AND license <> '')"
            " OR (license_status = 'unknown' AND license IS NULL)",
            name="ck_documents_license",
        ),
    )

    source_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("sources.id", ondelete="RESTRICT"), nullable=False
    )
    url: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    language: Mapped[str] = mapped_column(Text, nullable=False)
    published_status: Mapped[PublishedStatus] = mapped_column(
        pg_enum(PublishedStatus, "published_status"), nullable=False
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    license_status: Mapped[LicenseStatus] = mapped_column(
        pg_enum(LicenseStatus, "license_status"), nullable=False
    )
    license: Mapped[str | None] = mapped_column(Text, nullable=True)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    run_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("collection_runs.id", ondelete="RESTRICT"), nullable=False
    )
    # Se calcula con los embeddings (T052); hasta entonces queda vacío.
    embedding: Mapped[list[float] | None] = mapped_column(Vector(384), nullable=True)
    origin_group_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("origin_groups.id", ondelete="SET NULL"), nullable=True
    )

    source: Mapped[Source] = relationship()
    segments: Mapped[list[DocumentSegment]] = relationship(
        back_populates="document", cascade="all, delete-orphan", order_by="DocumentSegment.idx"
    )


class DocumentSegment(Base):
    """Frase de un documento: `content[start_char:end_char]`, identificador D{doc}.S{idx}."""

    __tablename__ = "document_segments"
    __table_args__ = (
        CheckConstraint(
            "start_char >= 0 AND start_char < end_char", name="ck_document_segments_range"
        ),
    )

    document_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True
    )
    idx: Mapped[int] = mapped_column(Integer, primary_key=True)
    start_char: Mapped[int] = mapped_column(Integer, nullable=False)
    end_char: Mapped[int] = mapped_column(Integer, nullable=False)

    document: Mapped[Document] = relationship(back_populates="segments")


class DocumentTopic(Base):
    """Relación que comprueba que una evidencia pertenece al tema (FR-030)."""

    __tablename__ = "document_topics"

    document_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True
    )
    topic_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("topics.id", ondelete="CASCADE"), primary_key=True
    )
    matched_keywords: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)

    document: Mapped[Document] = relationship()
