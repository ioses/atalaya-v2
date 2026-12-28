"""T042: recogida periódica diaria mientras la app está en marcha (FR-004, research.md §5)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from atalaya.db.models import CollectionKind, CollectionRun, SignalsStatus, Topic
from atalaya.ingest.scheduler import COLLECTION_INTERVAL, last_periodic_finish, next_run_time

NOW = datetime(2026, 12, 27, 10, 0, tzinfo=UTC)


def test_sin_recogidas_periodicas_previas_se_lanza_al_arrancar() -> None:
    assert next_run_time(None, NOW) == NOW


def test_si_la_ultima_fue_hace_mas_de_24_horas_se_lanza_al_arrancar() -> None:
    assert next_run_time(NOW - timedelta(hours=25), NOW) == NOW


def test_si_la_ultima_fue_hace_menos_de_24_horas_se_espera() -> None:
    last = NOW - timedelta(hours=5)
    assert next_run_time(last, NOW) == last + COLLECTION_INTERVAL
    assert timedelta(hours=24) == COLLECTION_INTERVAL


def test_cuentan_las_periodicas_terminadas_y_no_las_manuales(db_session: Session) -> None:
    topic = Topic(name="T", description="d", horizon_year=2030)
    db_session.add(topic)
    db_session.flush()
    periodic_finish = NOW - timedelta(hours=30)
    db_session.add_all(
        [
            CollectionRun(
                topic_id=topic.id,
                kind=CollectionKind.PERIODIC,
                started_at=periodic_finish,
                finished_at=periodic_finish,
                signals_status=SignalsStatus.SKIPPED_UNCALIBRATED,
            ),
            CollectionRun(
                topic_id=topic.id,
                kind=CollectionKind.MANUAL,
                started_at=NOW,
                finished_at=NOW,
                signals_status=SignalsStatus.SKIPPED_UNCALIBRATED,
            ),
            CollectionRun(
                topic_id=topic.id, kind=CollectionKind.PERIODIC, started_at=NOW, finished_at=None
            ),
        ]
    )
    db_session.flush()

    assert last_periodic_finish(db_session) == periodic_finish


def test_la_recogida_inicial_cuenta_como_periodica(db_session: Session) -> None:
    """La primera recogida de un tema se registra como inicial y cuenta para el reloj diario."""
    topic = Topic(name="T", description="d", horizon_year=2030)
    db_session.add(topic)
    db_session.flush()
    initial_finish = NOW - timedelta(hours=2)
    db_session.add(
        CollectionRun(
            topic_id=topic.id,
            kind=CollectionKind.INITIAL,
            started_at=initial_finish,
            finished_at=initial_finish,
            signals_status=SignalsStatus.SKIPPED_UNCALIBRATED,
        )
    )
    db_session.flush()

    last = last_periodic_finish(db_session)
    assert last == initial_finish
    assert next_run_time(last, NOW) == initial_finish + COLLECTION_INTERVAL
