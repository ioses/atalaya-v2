"""Motor y sesiones de base de datos (T013)."""

from __future__ import annotations

from collections.abc import Iterator

from fastapi import Request
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from atalaya.config import Settings


def build_engine(settings: Settings) -> Engine:
    # connect_timeout corto: /health debe responder 503 enseguida si la base de datos no está.
    return create_engine(
        settings.database_url, pool_pre_ping=True, connect_args={"connect_timeout": 5}
    )


def build_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)


def get_session(request: Request) -> Iterator[Session]:
    """Dependencia de FastAPI: una sesión por petición."""
    factory: sessionmaker[Session] = request.app.state.session_factory
    with factory() as session:
        yield session
