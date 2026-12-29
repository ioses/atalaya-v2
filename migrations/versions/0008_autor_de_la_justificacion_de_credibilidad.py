"""Autor de la justificación de la credibilidad de una señal (FR-017b, data-model.md §3).

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-29 19:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "signals",
        sa.Column(
            "credibility_justification_by",
            postgresql.ENUM("system", "analyst", name="authored_by", create_type=False),
            server_default="system",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("signals", "credibility_justification_by")
