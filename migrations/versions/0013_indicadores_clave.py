"""Indicadores clave de cada escenario (FR-026).

Un indicador clave va al cuerpo del informe; los demás, solo al anexo. Por defecto es clave el
primero de cada escenario (el de menor id), también en los conjuntos ya validados: es lo que
el cuerpo mostraba hasta ahora.

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-31 10:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "scenario_signposts",
        sa.Column("is_key", sa.Boolean(), server_default="false", nullable=False),
    )
    op.execute(
        "UPDATE scenario_signposts SET is_key = true WHERE id IN "
        "(SELECT min(id) FROM scenario_signposts GROUP BY scenario_id)"
    )


def downgrade() -> None:
    op.drop_column("scenario_signposts", "is_key")
