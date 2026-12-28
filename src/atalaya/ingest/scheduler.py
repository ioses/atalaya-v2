"""Recogida periódica diaria mientras la aplicación está en marcha (T049, research.md §5).

Al arrancar, si la última recogida periódica terminó hace más de 24 h (o nunca hubo), se lanza
una enseguida; después, cada 24 h. Cuentan las periódicas y la inicial de cada tema; las
manuales no cuentan para este reloj.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from atalaya.config import Settings
from atalaya.db.models import CollectionKind, CollectionRun, Topic
from atalaya.ingest.collector import CollectionInProgress, Collector
from atalaya.ingest.connectors.base import build_http_client

COLLECTION_INTERVAL = timedelta(hours=24)
logger = logging.getLogger(__name__)


def last_periodic_finish(session: Session) -> datetime | None:
    return session.scalar(
        select(func.max(CollectionRun.finished_at)).where(
            # La recogida inicial de un tema cuenta como periódica para el siguiente disparo.
            CollectionRun.kind.in_([CollectionKind.PERIODIC, CollectionKind.INITIAL]),
            CollectionRun.finished_at.is_not(None),
        )
    )


def next_run_time(last_finished: datetime | None, now: datetime) -> datetime:
    if last_finished is None or now - last_finished >= COLLECTION_INTERVAL:
        return now
    return last_finished + COLLECTION_INTERVAL


def collect_all_topics(session_factory: sessionmaker[Session], settings: Settings) -> None:
    """Recoge todos los temas; el fallo de uno no impide recoger los demás."""
    with session_factory() as session:
        topic_ids = list(session.scalars(select(Topic.id).order_by(Topic.id)))
    for topic_id in topic_ids:
        with session_factory() as session, build_http_client() as http:
            topic = session.get(Topic, topic_id)
            if topic is None:
                continue
            try:
                Collector(session, settings, http).collect_topic(topic, CollectionKind.PERIODIC)
                session.commit()
            except CollectionInProgress:
                session.rollback()
                logger.info("Tema %s: ya había una recogida en curso", topic_id)
            except Exception:
                session.rollback()
                logger.exception("Tema %s: la recogida periódica falló", topic_id)


def start_scheduler(
    session_factory: sessionmaker[Session], settings: Settings
) -> BackgroundScheduler:
    now = datetime.now(UTC)
    try:
        with session_factory() as session:
            first = next_run_time(last_periodic_finish(session), now)
    except SQLAlchemyError:
        # Sin base de datos la app arranca igualmente (/health responderá 503).
        logger.warning("No se pudo leer la última recogida periódica; se programa una ahora")
        first = now
    scheduler = BackgroundScheduler(timezone=UTC)
    scheduler.add_job(
        collect_all_topics,
        "interval",
        hours=24,
        next_run_time=first,
        args=[session_factory, settings],
        id="recogida_diaria",
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()
    return scheduler
