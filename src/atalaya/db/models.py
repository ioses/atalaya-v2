"""Modelos SQLAlchemy (data-model.md). Cada tabla nueva llega con su migración de Alembic."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import Enum as PyEnum
from enum import StrEnum

from sqlalchemy import (
    ARRAY,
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
    consecutive_failures: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    oldest_available_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    topics: Mapped[list[Topic]] = relationship(
        secondary=topic_sources, back_populates="sources", order_by="Topic.name"
    )
