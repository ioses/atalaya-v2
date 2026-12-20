"""Registro de uso de modelos: tabla model_calls (T026, data-model.md §6).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-20
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PURPOSE = sa.Enum(
    "propose_signals",
    "propose_drivers",
    "propose_scenarios",
    "generate_report",
    name="model_call_purpose",
)
OUTCOME = sa.Enum("ok", "error", "refusal", "max_tokens", name="model_call_outcome")


def upgrade() -> None:
    op.create_table(
        "model_calls",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("purpose", PURPOSE, nullable=False),
        sa.Column("effort", sa.Text(), nullable=False),
        sa.Column("input_tokens", sa.BigInteger(), nullable=True),
        sa.Column("output_tokens", sa.BigInteger(), nullable=True),
        sa.Column("estimated_cost_usd", sa.Numeric(10, 4), nullable=True),
        sa.Column("related_type", sa.Text(), nullable=False),
        sa.Column("related_id", sa.BigInteger(), nullable=False),
        sa.Column("outcome", OUTCOME, nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )


def downgrade() -> None:
    op.drop_table("model_calls")
    OUTCOME.drop(op.get_bind(), checkfirst=True)
    PURPOSE.drop(op.get_bind(), checkfirst=True)
