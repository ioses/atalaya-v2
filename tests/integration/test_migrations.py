"""Las migraciones y los modelos SQLAlchemy coinciden (T013, T026).

Si alguien cambia un modelo sin su migración (o al revés), este test falla.
"""

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Engine, text

from atalaya.db.models import Base


def test_modelos_y_migraciones_no_difieren(engine: Engine) -> None:
    with engine.connect() as conn:
        context = MigrationContext.configure(conn, opts={"compare_type": True})
        diff = compare_metadata(context, Base.metadata)
    assert diff == []


def test_la_extension_vector_esta_instalada(engine: Engine) -> None:
    with engine.connect() as conn:
        version = conn.execute(
            text("select extversion from pg_extension where extname = 'vector'")
        ).scalar_one_or_none()
    assert version is not None
