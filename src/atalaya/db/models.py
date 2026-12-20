"""Modelos SQLAlchemy (data-model.md). Cada tabla nueva llega con su migración de Alembic."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import Enum as PyEnum
from enum import StrEnum

from sqlalchemy import BigInteger, DateTime, Enum, Identity, Numeric, Text, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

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
