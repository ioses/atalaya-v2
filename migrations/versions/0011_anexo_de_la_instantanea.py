"""Anexo de la instantánea y fiabilidad de las fuentes de los informes ya generados.

La instantánea es inmutable (FR-033): los informes generados antes de que guardara la fiabilidad
de las fuentes la reciben en un anexo en el que solo se puede insertar. Se rellena con el valor
vigente, que es el de la generación: ninguna fuente de los temas de los informes 1–3 se modificó
después de generarlos (comprobado el 2026-12-30 con sources.updated_at < reports.created_at).

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-30 20:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

REASON = (
    "Rellenado al crear el anexo con la fiabilidad vigente de las fuentes del tema y de los "
    "documentos citados; igual a la de la generación si la fuente no se modificó después."
)


def upgrade() -> None:
    op.create_table(
        "report_snapshot_addenda",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("snapshot_id", sa.BigInteger(), nullable=False),
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("value", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["snapshot_id"], ["report_snapshots.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("snapshot_id", "key", name="uq_report_snapshot_addenda_key"),
    )
    op.execute(
        """
        CREATE FUNCTION report_snapshot_addenda_immutable() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'report_snapshot_addenda es inmutable (anexo %)', OLD.id;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        "CREATE TRIGGER report_snapshot_addenda_no_update BEFORE UPDATE ON report_snapshot_addenda "
        "FOR EACH ROW EXECUTE FUNCTION report_snapshot_addenda_immutable()"
    )
    op.execute(
        sa.text(
            """
            INSERT INTO report_snapshot_addenda (snapshot_id, key, value, reason)
            SELECT rs.id, 'source_reliability',
                   jsonb_object_agg(src.id::text, src.reliability), :reason
            FROM report_snapshots rs
            JOIN reports r ON r.id = rs.report_id
            JOIN sources src ON src.id IN (
                SELECT ts.source_id FROM topic_sources ts WHERE ts.topic_id = r.topic_id
                UNION
                SELECT d.source_id FROM claims c
                JOIN citations ci ON ci.claim_id = c.id
                JOIN documents d ON d.id = ci.document_id
                WHERE c.report_id = r.id
            )
            WHERE NOT rs.payload ? 'source_reliability'
            GROUP BY rs.id
            """
        ).bindparams(reason=REASON)
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER report_snapshot_addenda_no_update ON report_snapshot_addenda")
    op.execute("DROP FUNCTION report_snapshot_addenda_immutable()")
    op.drop_table("report_snapshot_addenda")
