"""Traducciones de conjuntos de escenarios (T087).

Un conjunto tiene idioma; una traducción es otro conjunto del mismo tema y con los mismos ejes,
que apunta al original (`translation_of_id`) y lleva los nombres de los ejes traducidos
(`axis_a_label`, `axis_b_label`). Como mucho una traducción por original e idioma. Los
conjuntos existentes se escribieron en español.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-30 23:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TYPE model_call_purpose ADD VALUE IF NOT EXISTS 'translate_scenarios'")
    op.add_column(
        "scenario_sets",
        sa.Column("language", sa.Text(), server_default="es", nullable=False),
    )
    op.add_column("scenario_sets", sa.Column("translation_of_id", sa.BigInteger(), nullable=True))
    op.add_column("scenario_sets", sa.Column("axis_a_label", sa.Text(), nullable=True))
    op.add_column("scenario_sets", sa.Column("axis_b_label", sa.Text(), nullable=True))
    op.create_foreign_key(
        "scenario_sets_translation_of_id_fkey",
        "scenario_sets",
        "scenario_sets",
        ["translation_of_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "ck_scenario_sets_language", "scenario_sets", "language IN ('es', 'en')"
    )
    op.create_check_constraint(
        "ck_scenario_sets_translation_labels",
        "scenario_sets",
        "translation_of_id IS NULL OR (btrim(coalesce(axis_a_label, '')) <> '' "
        "AND btrim(coalesce(axis_b_label, '')) <> '')",
    )
    op.create_index(
        "uq_scenario_sets_translation_language",
        "scenario_sets",
        ["translation_of_id", "language"],
        unique=True,
        postgresql_where=sa.text("translation_of_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_scenario_sets_translation_language", table_name="scenario_sets")
    op.drop_constraint("ck_scenario_sets_translation_labels", "scenario_sets", type_="check")
    op.drop_constraint("ck_scenario_sets_language", "scenario_sets", type_="check")
    op.drop_constraint("scenario_sets_translation_of_id_fkey", "scenario_sets", type_="foreignkey")
    for column in ("axis_b_label", "axis_a_label", "translation_of_id", "language"):
        op.drop_column("scenario_sets", column)
    # PostgreSQL no permite quitar un valor de un enum: 'translate_scenarios' se queda.
