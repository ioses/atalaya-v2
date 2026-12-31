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
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    SmallInteger,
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


# --- Señales (Historia 2; data-model.md §2–§3) --------------------------------------------


class PairDecidedBy(StrEnum):
    RULE_CANONICAL = "rule_canonical"
    RULE_NEAR_DUPLICATE = "rule_near_duplicate"
    RULE_AGENCY = "rule_agency"
    MODEL = "model"


class PairOrigin(StrEnum):
    SAME = "same"
    INDEPENDENT = "independent"
    UNKNOWN = "unknown"


class DocumentPairAssessment(TimestampedTable, Base):
    """Resultado del paso 2 de la comparación de un par candidato (research.md §8)."""

    __tablename__ = "document_pair_assessments"
    __table_args__ = (
        UniqueConstraint("document_a_id", "document_b_id", name="uq_pair_assessments_pair"),
        CheckConstraint("document_a_id < document_b_id", name="ck_pair_assessments_order"),
    )

    document_a_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    document_b_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    similarity: Mapped[float] = mapped_column(Float, nullable=False)
    decided_by: Mapped[PairDecidedBy] = mapped_column(
        pg_enum(PairDecidedBy, "pair_decided_by"), nullable=False
    )
    same_fact: Mapped[bool] = mapped_column(Boolean, nullable=False)
    origin: Mapped[PairOrigin] = mapped_column(pg_enum(PairOrigin, "pair_origin"), nullable=False)
    marker: Mapped[str | None] = mapped_column(Text, nullable=True)
    same_fact_segment_ids: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default="{}"
    )
    origin_segment_ids: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default="{}"
    )
    model_call_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("model_calls.id", ondelete="RESTRICT"), nullable=True
    )


class Steep(StrEnum):
    S = "S"
    T = "T"
    E = "E"
    EN = "En"
    P = "P"
    L = "L"
    SEC = "Sec"


class AuthoredBy(StrEnum):
    SYSTEM = "system"
    ANALYST = "analyst"


class SignalStatus(StrEnum):
    PROPOSED = "proposed"
    ACCEPTED = "accepted"
    DISCARDED = "discarded"


class Signal(TimestampedTable, Base):
    """Señal (data-model.md §3)."""

    __tablename__ = "signals"
    __table_args__ = (
        CheckConstraint("credibility BETWEEN 1 AND 6", name="ck_signals_credibility"),
        Index("ix_signals_topic_status", "topic_id", "status"),
    )

    topic_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("topics.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    justification: Mapped[str] = mapped_column(Text, nullable=False)
    # Frases (D{doc}.S{n}) de sus propios documentos que sostienen título y justificación.
    title_segment_ids: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default="{}"
    )
    justification_segment_ids: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default="{}"
    )
    steep_primary: Mapped[Steep] = mapped_column(pg_enum(Steep, "steep"), nullable=False)
    steep_secondary: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default="{}"
    )
    steep_tie: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    credibility: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    credibility_justification: Mapped[str] = mapped_column(Text, nullable=False)
    # Quién escribió la justificación de la credibilidad: el sistema o el analista (FR-017b).
    credibility_justification_by: Mapped[AuthoredBy] = mapped_column(
        pg_enum(AuthoredBy, "authored_by"), nullable=False, server_default="system"
    )
    independent_origins: Mapped[int] = mapped_column(Integer, nullable=False)
    undetermined_origins: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    relevance: Mapped[float | None] = mapped_column(Float, nullable=True)
    novelty: Mapped[float | None] = mapped_column(Float, nullable=True)
    weak_candidate: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    authored_by: Mapped[AuthoredBy] = mapped_column(
        pg_enum(AuthoredBy, "authored_by"), nullable=False
    )
    status: Mapped[SignalStatus] = mapped_column(
        pg_enum(SignalStatus, "signal_status"), nullable=False
    )
    needs_review: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    new_evidence_since_decision: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="0"
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    proposed_in_run_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("collection_runs.id", ondelete="SET NULL"), nullable=True
    )
    model_call_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("model_calls.id", ondelete="RESTRICT"), nullable=True
    )
    centroid: Mapped[list[float] | None] = mapped_column(Vector(384), nullable=True)

    evidence: Mapped[list[SignalEvidence]] = relationship(
        back_populates="signal", cascade="all, delete-orphan", order_by="SignalEvidence.added_at"
    )


class SignalEvidence(Base):
    __tablename__ = "signal_evidence"

    signal_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("signals.id", ondelete="CASCADE"), primary_key=True
    )
    document_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("documents.id", ondelete="RESTRICT"), primary_key=True
    )
    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    reviewed: Mapped[bool] = mapped_column(Boolean, nullable=False)

    signal: Mapped[Signal] = relationship(back_populates="evidence")
    document: Mapped[Document] = relationship()


# --- Drivers y conjuntos de escenarios (Historia 3; data-model.md §4) ---------------------


class DriverStatus(StrEnum):
    PROPOSED = "proposed"
    VALIDATED = "validated"
    REJECTED = "rejected"


driver_signals = Table(
    "driver_signals",
    Base.metadata,
    Column("driver_id", BigInteger, ForeignKey("drivers.id", ondelete="CASCADE"), primary_key=True),
    Column("signal_id", BigInteger, ForeignKey("signals.id", ondelete="CASCADE"), primary_key=True),
)


class Driver(TimestampedTable, Base):
    """Fuerza de cambio con impacto e incertidumbre 1–5 justificados (FR-018)."""

    __tablename__ = "drivers"
    __table_args__ = (
        CheckConstraint("impact BETWEEN 1 AND 5", name="ck_drivers_impact"),
        CheckConstraint("uncertainty BETWEEN 1 AND 5", name="ck_drivers_uncertainty"),
        Index("ix_drivers_topic_status", "topic_id", "status"),
    )

    topic_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("topics.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    impact: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    impact_justification: Mapped[str] = mapped_column(Text, nullable=False)
    uncertainty: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    uncertainty_justification: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[DriverStatus] = mapped_column(
        pg_enum(DriverStatus, "driver_status"), nullable=False
    )
    authored_by: Mapped[AuthoredBy] = mapped_column(
        pg_enum(AuthoredBy, "authored_by"), nullable=False
    )
    model_call_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("model_calls.id", ondelete="RESTRICT"), nullable=True
    )

    signals: Mapped[list[Signal]] = relationship(secondary=driver_signals, order_by="Signal.id")


class ScenarioSetStatus(StrEnum):
    DRAFT = "draft"
    VALIDATED = "validated"


class ScenarioSet(TimestampedTable, Base):
    """Conjunto 2×2: pregunta focal, horizonte, dos ejes y sus cuatro polos (FR-019–FR-021)."""

    __tablename__ = "scenario_sets"
    __table_args__ = (
        CheckConstraint("axis_a_driver_id <> axis_b_driver_id", name="ck_scenario_sets_axes"),
        CheckConstraint(
            "btrim(axis_a_pole_1) <> '' AND btrim(axis_a_pole_2) <> '' "
            "AND btrim(axis_b_pole_1) <> '' AND btrim(axis_b_pole_2) <> ''",
            name="ck_scenario_sets_poles",
        ),
        CheckConstraint("btrim(focal_question) <> ''", name="ck_scenario_sets_focal_question"),
        CheckConstraint("language IN ('es', 'en')", name="ck_scenario_sets_language"),
        CheckConstraint(
            "translation_of_id IS NULL OR (btrim(coalesce(axis_a_label, '')) <> '' "
            "AND btrim(coalesce(axis_b_label, '')) <> '')",
            name="ck_scenario_sets_translation_labels",
        ),
        Index(
            "uq_scenario_sets_translation_language",
            "translation_of_id",
            "language",
            unique=True,
            postgresql_where=text("translation_of_id IS NOT NULL"),
        ),
    )

    topic_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("topics.id", ondelete="CASCADE"), nullable=False
    )
    # Idioma de los textos del analista. Una traducción apunta a su original (T087) y lleva
    # los nombres de los ejes traducidos; el original usa los nombres de sus drivers.
    language: Mapped[str] = mapped_column(Text, nullable=False, server_default="es")
    translation_of_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("scenario_sets.id", ondelete="RESTRICT"), nullable=True
    )
    axis_a_label: Mapped[str | None] = mapped_column(Text, nullable=True)
    axis_b_label: Mapped[str | None] = mapped_column(Text, nullable=True)
    focal_question: Mapped[str] = mapped_column(Text, nullable=False)
    horizon_year: Mapped[int] = mapped_column(Integer, nullable=False)
    axis_a_driver_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("drivers.id", ondelete="RESTRICT"), nullable=False
    )
    axis_b_driver_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("drivers.id", ondelete="RESTRICT"), nullable=False
    )
    axis_a_pole_1: Mapped[str] = mapped_column(Text, nullable=False)
    axis_a_pole_2: Mapped[str] = mapped_column(Text, nullable=False)
    axis_b_pole_1: Mapped[str] = mapped_column(Text, nullable=False)
    axis_b_pole_2: Mapped[str] = mapped_column(Text, nullable=False)
    correlation_warning: Mapped[bool] = mapped_column(Boolean, nullable=False)
    status: Mapped[ScenarioSetStatus] = mapped_column(
        pg_enum(ScenarioSetStatus, "scenario_set_status"), nullable=False
    )
    model_call_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("model_calls.id", ondelete="RESTRICT"), nullable=True
    )

    axis_a: Mapped[Driver] = relationship(foreign_keys=[axis_a_driver_id])
    axis_b: Mapped[Driver] = relationship(foreign_keys=[axis_b_driver_id])
    scenarios: Mapped[list[Scenario]] = relationship(
        back_populates="scenario_set",
        cascade="all, delete-orphan",
        order_by="(Scenario.pole_a, Scenario.pole_b)",
    )
    translation_of: Mapped[ScenarioSet | None] = relationship(
        remote_side="ScenarioSet.id", back_populates="translations"
    )
    translations: Mapped[list[ScenarioSet]] = relationship(
        back_populates="translation_of", order_by="ScenarioSet.id"
    )

    @property
    def axis_a_name(self) -> str:
        """Nombre del eje A en el idioma del conjunto."""
        return self.axis_a_label or self.axis_a.name

    @property
    def axis_b_name(self) -> str:
        return self.axis_b_label or self.axis_b.name


# --- Escenarios (Historia 4; data-model.md §4) --------------------------------------------


class Level(StrEnum):
    """Nivel ordinal para plausibilidad y confianza: bajo, medio, alto."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ScenarioStatus(StrEnum):
    DRAFT = "draft"
    VALIDATED = "validated"


scenario_signals = Table(
    "scenario_signals",
    Base.metadata,
    Column(
        "scenario_id", BigInteger, ForeignKey("scenarios.id", ondelete="CASCADE"), primary_key=True
    ),
    Column("signal_id", BigInteger, ForeignKey("signals.id", ondelete="CASCADE"), primary_key=True),
)


class Scenario(TimestampedTable, Base):
    """Uno de los cuatro escenarios del 2×2: una combinación de polos (FR-022, FR-025)."""

    __tablename__ = "scenarios"
    __table_args__ = (
        UniqueConstraint("set_id", "pole_a", "pole_b", name="uq_scenarios_poles"),
        CheckConstraint("pole_a IN (1, 2) AND pole_b IN (1, 2)", name="ck_scenarios_poles"),
        CheckConstraint(
            "plausibility IS NULL OR btrim(coalesce(plausibility_justification, '')) <> ''",
            name="ck_scenarios_plausibility_justified",
        ),
    )

    set_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("scenario_sets.id", ondelete="CASCADE"), nullable=False
    )
    pole_a: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    pole_b: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    narrative: Mapped[str] = mapped_column(Text, nullable=False)
    logic: Mapped[str] = mapped_column(Text, nullable=False)
    implications: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    # Sin valor por defecto: la asigna el analista con justificación (FR-025).
    plausibility: Mapped[Level | None] = mapped_column(pg_enum(Level, "level"), nullable=True)
    plausibility_justification: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[ScenarioStatus] = mapped_column(
        pg_enum(ScenarioStatus, "scenario_status"), nullable=False
    )

    scenario_set: Mapped[ScenarioSet] = relationship(back_populates="scenarios")
    assumptions: Mapped[list[ScenarioAssumption]] = relationship(
        back_populates="scenario", cascade="all, delete-orphan", order_by="ScenarioAssumption.id"
    )
    signposts: Mapped[list[ScenarioSignpost]] = relationship(
        back_populates="scenario", cascade="all, delete-orphan", order_by="ScenarioSignpost.id"
    )
    signals: Mapped[list[Signal]] = relationship(secondary=scenario_signals, order_by="Signal.id")


class ScenarioAssumption(TimestampedTable, Base):
    __tablename__ = "scenario_assumptions"
    __table_args__ = (CheckConstraint("btrim(text) <> ''", name="ck_scenario_assumptions_text"),)

    scenario_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("scenarios.id", ondelete="CASCADE"), nullable=False
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[Level] = mapped_column(pg_enum(Level, "level"), nullable=False)

    scenario: Mapped[Scenario] = relationship(back_populates="assumptions")


class ScenarioSignpost(TimestampedTable, Base):
    """Indicador de alerta temprana: qué se observa, umbral y dónde se sigue (FR-024)."""

    __tablename__ = "scenario_signposts"
    __table_args__ = (
        CheckConstraint(
            "btrim(observable) <> '' AND btrim(threshold) <> '' AND btrim(tracking_source) <> ''",
            name="ck_scenario_signposts_fields",
        ),
    )

    scenario_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("scenarios.id", ondelete="CASCADE"), nullable=False
    )
    observable: Mapped[str] = mapped_column(Text, nullable=False)
    threshold: Mapped[str] = mapped_column(Text, nullable=False)
    tracking_source: Mapped[str] = mapped_column(Text, nullable=False)
    # Indicador clave: va al cuerpo del informe (FR-026). Por defecto, el primero de cada
    # escenario; el analista lo cambia mientras el conjunto está en borrador.
    is_key: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )

    scenario: Mapped[Scenario] = relationship(back_populates="signposts")


# --- Informes (Historia 5; data-model.md §5) ----------------------------------------------


class ReportStatus(StrEnum):
    DRAFT = "draft"
    BLOCKED = "blocked"
    VERIFIED = "verified"
    EXPORTED = "exported"


class ClaimSection(StrEnum):
    SUMMARY = "summary"
    CURRENT_SITUATION = "current_situation"
    KEY_SIGNALS = "key_signals"
    DRIVERS = "drivers"
    SCENARIOS = "scenarios"
    IMPLICATIONS = "implications"
    SIGNPOSTS = "signposts"
    METHODOLOGY = "methodology"


class ClaimKind(StrEnum):
    FACT = "fact"
    TREND = "trend"
    JUDGMENT = "judgment"


class ClaimAuthorship(StrEnum):
    SYSTEM = "system"
    ANALYST_EDITED = "analyst_edited"
    ANALYST_WRITTEN = "analyst_written"


class ClaimEditAction(StrEnum):
    EDIT = "edit"
    DELETE = "delete"
    ADD = "add"


class Report(TimestampedTable, Base):
    """Informe trazable (FR-026–FR-035). Su estado lo decide solo el verificador."""

    __tablename__ = "reports"
    __table_args__ = (
        CheckConstraint("language IN ('es', 'en')", name="ck_reports_language"),
        Index("ix_reports_topic", "topic_id"),
    )

    topic_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("topics.id", ondelete="CASCADE"), nullable=False
    )
    scenario_set_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("scenario_sets.id", ondelete="RESTRICT"), nullable=False
    )
    language: Mapped[str] = mapped_column(Text, nullable=False)
    cutoff_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[ReportStatus] = mapped_column(
        pg_enum(ReportStatus, "report_status"), nullable=False
    )
    # Obligatoria tras generar; la instantánea se crea justo después del informe.
    snapshot_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("report_snapshots.id", ondelete="RESTRICT", use_alter=True),
        nullable=True,
    )
    word_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    # {"topic": {source, percent} | null, "citations": {source, percent} | null} (FR-034).
    dominance_warning: Mapped[dict[str, object] | None] = mapped_column(JSONB, nullable=True)
    degraded_sources: Mapped[list[str]] = mapped_column(JSONB, nullable=False, server_default="[]")
    model_call_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("model_calls.id", ondelete="RESTRICT"), nullable=True
    )

    topic: Mapped[Topic] = relationship()
    scenario_set: Mapped[ScenarioSet] = relationship()
    claims: Mapped[list[Claim]] = relationship(
        back_populates="report",
        cascade="all, delete-orphan",
        order_by="(Claim.section, Claim.position, Claim.id)",
    )


class Claim(TimestampedTable, Base):
    """Afirmación: hecho, tendencia o juicio (FR-028). Se borra solo de forma lógica (FR-031)."""

    __tablename__ = "claims"
    __table_args__ = (
        # Sin CHECK de confianza en los juicios: un borrador del modelo sin ella se guarda y el
        # verificador lo bloquea (regla 1) para que el analista lo vea; la ruta del analista
        # lo rechaza con 422 (FR-028, contracts/llm-outputs.md §5).
        CheckConstraint("btrim(text) <> ''", name="ck_claims_text"),
    )

    report_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("reports.id", ondelete="CASCADE"), nullable=False
    )
    section: Mapped[ClaimSection] = mapped_column(
        pg_enum(ClaimSection, "claim_section"), nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[ClaimKind] = mapped_column(pg_enum(ClaimKind, "claim_kind"), nullable=False)
    confidence: Mapped[Level | None] = mapped_column(pg_enum(Level, "level"), nullable=True)
    authorship: Mapped[ClaimAuthorship] = mapped_column(
        pg_enum(ClaimAuthorship, "claim_authorship"), nullable=False
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    report: Mapped[Report] = relationship(back_populates="claims")
    citations: Mapped[list[Citation]] = relationship(
        back_populates="claim", cascade="all, delete-orphan", order_by="Citation.id"
    )


class Citation(TimestampedTable, Base):
    """Cita por fragmento: frases contiguas de un documento; el texto lo copia el sistema.

    `segment_ids` guarda los identificadores tal como llegaron (del modelo o del analista):
    si alguno está mal formado, es de otro documento o no existe, `document_id`, las frases o la
    cita quedan vacíos y el verificador lo muestra como fallo (contracts/llm-outputs.md §5)."""

    __tablename__ = "citations"
    __table_args__ = (
        CheckConstraint(
            "first_segment_idx IS NULL OR last_segment_idx IS NULL"
            " OR first_segment_idx <= last_segment_idx",
            name="ck_citations_segment_order",
        ),
    )

    claim_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("claims.id", ondelete="CASCADE"), nullable=False
    )
    segment_ids: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    document_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("documents.id", ondelete="RESTRICT"), nullable=True
    )
    first_segment_idx: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_segment_idx: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quote: Mapped[str] = mapped_column(Text, nullable=False, server_default="")

    claim: Mapped[Claim] = relationship(back_populates="citations")
    document: Mapped[Document | None] = relationship()


class ClaimEdit(Base):
    """Historial de lo que hizo el analista con cada afirmación (FR-031)."""

    __tablename__ = "claim_edits"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    claim_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("claims.id", ondelete="CASCADE"), nullable=False
    )
    action: Mapped[ClaimEditAction] = mapped_column(
        pg_enum(ClaimEditAction, "claim_edit_action"), nullable=False
    )
    before: Mapped[dict[str, object] | None] = mapped_column(JSONB, nullable=True)
    after: Mapped[dict[str, object] | None] = mapped_column(JSONB, nullable=True)
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class VerificationRun(Base):
    __tablename__ = "verification_runs"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    report_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("reports.id", ondelete="CASCADE"), nullable=False
    )
    run_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    # Lista de {claim_id, rule, detail}.
    failures: Mapped[list[dict[str, object]]] = mapped_column(JSONB, nullable=False)


class ReportSnapshot(Base):
    """Instantánea inmutable de las entradas del informe (FR-033, SC-008): un disparador de la
    base rechaza cualquier `UPDATE`."""

    __tablename__ = "report_snapshots"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    report_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("reports.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    payload: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ReportSnapshotAddendum(Base):
    """Dato añadido a una instantánea después de generarla, sin modificarla: p. ej. la fiabilidad
    de las fuentes de los informes generados antes de que la instantánea la guardara. Solo se
    inserta: un disparador de la base rechaza cualquier `UPDATE` (FR-033)."""

    __tablename__ = "report_snapshot_addenda"
    __table_args__ = (
        UniqueConstraint("snapshot_id", "key", name="uq_report_snapshot_addenda_key"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    snapshot_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("report_snapshots.id", ondelete="CASCADE"), nullable=False
    )
    key: Mapped[str] = mapped_column(Text, nullable=False)
    value: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
