"""T041: recogida por las rutas reales (Historia 2, escenarios 1–3 y 12; Historia 1, escenario 6).

Las fuentes externas se simulan solo en su frontera HTTP con `respx`.
"""

from __future__ import annotations

from collections.abc import Callable

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select, text
from sqlalchemy.orm import Session

from atalaya.db.models import (
    CollectionRun,
    CollectionRunSource,
    Document,
    DocumentSegment,
    DocumentTopic,
    LicenseStatus,
    RunSourceOutcome,
    SignalsStatus,
    Source,
    SourceStatus,
    Topic,
)
from atalaya.ingest.collector import LOCK_NAMESPACE
from tests.integration.feeds import Item, article_page, rss
from tests.integration.us1_helpers import create_source, source_form, topic_form

RELEVANT = (
    "The European Commission published its proposal for the next Framework Programme. "
    "Member States will negotiate the budget during the coming months."
)
OTHER = "The weather was sunny across the region and markets were calm during the weekend."
HOSTS = ("a.example", "b.example", "c.example")


def _feed_url(host: str) -> str:
    return f"https://{host}/rss.xml"


def _make_topic(
    client: TestClient,
    session: Session,
    csrf_token: str,
    *,
    window: str = "",
    unconfirmed: str | None = None,
    licenses: dict[str, str | None] | None = None,
) -> Topic:
    ids = []
    for host in HOSTS:
        license_text = (licenses or {}).get(host, "CC BY 4.0")
        ids.append(
            create_source(
                client,
                session,
                csrf_token,
                name=f"Fuente {host}",
                homepage_url=f"https://{host}/",
                channel_url=_feed_url(host),
                license_status="known" if license_text else "unknown",
                license=license_text or "",
                tos_confirmed=None if host == unconfirmed else "on",
            )
        )
    response = client.post(
        "/topics",
        data=topic_form(
            csrf_token,
            ids,
            name="Programa Marco",
            keywords_es="Programa Marco",
            keywords_en="Framework Programme",
            initial_window_days=window,
        ),
        follow_redirects=False,
    )
    assert response.status_code == 303
    return session.scalars(select(Topic).where(Topic.name == "Programa Marco")).one()


def _robots(respx_mock: respx.MockRouter, body: str = "User-agent: *\nAllow: /\n") -> None:
    for host in HOSTS:
        respx_mock.get(f"https://{host}/robots.txt").respond(200, text=body)


def _serve(respx_mock: respx.MockRouter, host: str, items: list[Item]) -> respx.Route:
    return respx_mock.get(_feed_url(host)).respond(200, text=rss(items))


def _collect(client: TestClient, topic: Topic, csrf_token: str) -> httpx.Response:
    return client.post(
        f"/topics/{topic.id}/collect", data={"csrf_token": csrf_token}, follow_redirects=False
    )


def _last_run(session: Session, topic: Topic) -> CollectionRun:
    session.expire_all()
    return session.scalars(
        select(CollectionRun)
        .where(CollectionRun.topic_id == topic.id)
        .order_by(CollectionRun.id.desc())
    ).first()  # type: ignore[return-value]


def _by_source(run: CollectionRun) -> dict[str, CollectionRunSource]:
    return {rs.source.name.removeprefix("Fuente "): rs for rs in run.sources}


def test_recogida_guarda_documentos_relevantes_con_su_procedencia(
    client: TestClient, db_session: Session, csrf_token: str, respx_mock: respx.MockRouter
) -> None:
    topic = _make_topic(client, db_session, csrf_token, licenses={"b.example": None})
    _robots(respx_mock)
    _serve(
        respx_mock,
        "a.example",
        [
            Item("FP10", "https://a.example/1", 2, content=f"<p>{RELEVANT}</p>"),
            Item("Tiempo", "https://a.example/2", 2, content=f"<p>{OTHER}</p>"),
        ],
    )
    _serve(
        respx_mock,
        "b.example",
        [
            Item("Sin fecha", "https://b.example/1", None, content=f"<p>{RELEVANT} Extra.</p>"),
        ],
    )
    _serve(respx_mock, "c.example", [])

    response = _collect(client, topic, csrf_token)

    run = _last_run(db_session, topic)
    assert response.status_code == 303
    assert response.headers["location"] == f"/topics/{topic.id}/runs/{run.id}"
    counts = _by_source(run)
    assert (counts["a.example"].saved, counts["a.example"].discarded_irrelevant) == (1, 1)
    assert (counts["b.example"].saved, counts["b.example"].discarded_irrelevant) == (1, 0)
    assert counts["c.example"].saved == 0
    assert all(rs.outcome == RunSourceOutcome.OK for rs in run.sources)

    docs = {d.url: d for d in db_session.scalars(select(Document))}
    a1 = docs["https://a.example/1"]
    assert a1.source.name == "Fuente a.example"
    assert a1.language == "en"
    assert len(a1.content_hash) == 64
    assert a1.retrieved_at is not None
    assert a1.published_at is not None
    assert (a1.license_status, a1.license) == (LicenseStatus.KNOWN, "CC BY 4.0")
    assert a1.run_id == run.id
    b1 = docs["https://b.example/1"]
    assert b1.published_at is None
    assert (b1.license_status, b1.license) == (LicenseStatus.UNKNOWN, None)
    link = db_session.scalars(select(DocumentTopic).where(DocumentTopic.document_id == a1.id)).one()
    assert (link.topic_id, link.matched_keywords) == (topic.id, ["Framework Programme"])

    page = client.get(response.headers["location"]).text
    assert "Fuente a.example" in page
    assert "umbrales sin calibrar" in page


def test_cada_documento_se_segmenta_en_la_misma_transaccion(
    client: TestClient, db_session: Session, csrf_token: str, respx_mock: respx.MockRouter
) -> None:
    topic = _make_topic(client, db_session, csrf_token)
    _robots(respx_mock)
    _serve(
        respx_mock,
        "a.example",
        [Item("FP10", "https://a.example/1", 1, content=f"<p>{RELEVANT}</p>")],
    )
    _serve(respx_mock, "b.example", [])
    _serve(respx_mock, "c.example", [])

    _collect(client, topic, csrf_token)

    doc = db_session.scalars(select(Document)).one()
    segments = db_session.scalars(
        select(DocumentSegment)
        .where(DocumentSegment.document_id == doc.id)
        .order_by(DocumentSegment.idx)
    ).all()
    assert [doc.content[s.start_char : s.end_char] for s in segments] == [
        "The European Commission published its proposal for the next Framework Programme.",
        "Member States will negotiate the budget during the coming months.",
    ]


def test_un_documento_republicado_sin_cambios_no_se_duplica(
    client: TestClient, db_session: Session, csrf_token: str, respx_mock: respx.MockRouter
) -> None:
    topic = _make_topic(client, db_session, csrf_token)
    _robots(respx_mock)
    _serve(
        respx_mock,
        "a.example",
        [
            # Publicado hoy: dentro del margen de reanudación, así que llega a la deduplicación.
            Item("FP10", "https://a.example/1", 0, content=f"<p>{RELEVANT}</p>")
        ],
    )
    _serve(respx_mock, "b.example", [])
    _serve(respx_mock, "c.example", [])

    _collect(client, topic, csrf_token)
    _collect(client, topic, csrf_token)

    assert db_session.scalar(select(func.count()).select_from(Document)) == 1
    second = _by_source(_last_run(db_session, topic))["a.example"]
    assert (second.saved, second.discarded_duplicate) == (0, 1)


def test_pagina_prohibida_por_robots_no_se_recoge(
    client: TestClient, db_session: Session, csrf_token: str, respx_mock: respx.MockRouter
) -> None:
    topic = _make_topic(client, db_session, csrf_token)
    _robots(respx_mock, body="User-agent: *\nDisallow: /privado/\n")
    page = respx_mock.get("https://a.example/privado/1")
    _serve(
        respx_mock,
        "a.example",
        [Item("Privada", "https://a.example/privado/1", 1, summary="Framework Programme.")],
    )
    _serve(respx_mock, "b.example", [])
    _serve(respx_mock, "c.example", [])

    _collect(client, topic, csrf_token)

    assert page.call_count == 0
    assert _by_source(_last_run(db_session, topic))["a.example"].blocked_robots == 1


def test_fuente_sin_condiciones_confirmadas_no_se_recoge(
    client: TestClient, db_session: Session, csrf_token: str, respx_mock: respx.MockRouter
) -> None:
    topic = _make_topic(client, db_session, csrf_token, unconfirmed="c.example")
    _robots(respx_mock)
    _serve(respx_mock, "a.example", [])
    _serve(respx_mock, "b.example", [])
    unconfirmed = _serve(
        respx_mock,
        "c.example",
        [Item("FP10", "https://c.example/1", 1, content=f"<p>{RELEVANT}</p>")],
    )

    _collect(client, topic, csrf_token)

    assert unconfirmed.call_count == 0
    run = _last_run(db_session, topic)
    assert _by_source(run)["c.example"].outcome == RunSourceOutcome.BLOCKED_TOS
    assert "condiciones de uso" in client.get(f"/topics/{topic.id}/runs/{run.id}").text


@pytest.mark.parametrize(("window", "expected"), [("", 1), ("90", 2)])
def test_periodo_inicial_de_30_o_90_dias(
    client: TestClient,
    db_session: Session,
    csrf_token: str,
    respx_mock: respx.MockRouter,
    window: str,
    expected: int,
) -> None:
    topic = _make_topic(client, db_session, csrf_token, window=window)
    _robots(respx_mock)
    _serve(
        respx_mock,
        "a.example",
        [
            Item("Reciente", "https://a.example/1", 10, content=f"<p>{RELEVANT}</p>"),
            Item("De hace 60 días", "https://a.example/2", 60, content=f"<p>{RELEVANT} Más.</p>"),
        ],
    )
    _serve(respx_mock, "b.example", [])
    _serve(respx_mock, "c.example", [])

    _collect(client, topic, csrf_token)

    assert db_session.scalar(select(func.count()).select_from(Document)) == expected


def test_fuente_con_menos_historial_muestra_desde_cuando_hay_documentos(
    client: TestClient, db_session: Session, csrf_token: str, respx_mock: respx.MockRouter
) -> None:
    topic = _make_topic(client, db_session, csrf_token)
    _robots(respx_mock)
    _serve(
        respx_mock,
        "a.example",
        [Item("FP10", "https://a.example/1", 7, content=f"<p>{RELEVANT}</p>")],
    )
    _serve(respx_mock, "b.example", [])
    _serve(respx_mock, "c.example", [])

    _collect(client, topic, csrf_token)

    db_session.expire_all()
    source = db_session.scalars(select(Source).where(Source.name == "Fuente a.example")).one()
    assert source.oldest_available_at is not None
    assert "Documentos desde" in client.get(f"/topics/{topic.id}").text


def test_tres_recogidas_fallidas_degradan_la_fuente_y_una_correcta_la_recupera(
    client: TestClient, db_session: Session, csrf_token: str, respx_mock: respx.MockRouter
) -> None:
    topic = _make_topic(client, db_session, csrf_token)
    _robots(respx_mock)
    failing = respx_mock.get(_feed_url("a.example")).respond(500)
    _serve(respx_mock, "b.example", [])
    _serve(respx_mock, "c.example", [])

    for attempt in range(1, 4):
        _collect(client, topic, csrf_token)
        db_session.expire_all()
        source = db_session.scalars(select(Source).where(Source.name == "Fuente a.example")).one()
        assert source.consecutive_failures == attempt
        assert source.status == (SourceStatus.DEGRADED if attempt == 3 else SourceStatus.ACTIVE)

    run = _last_run(db_session, topic)
    failed = _by_source(run)["a.example"]
    assert failed.outcome == RunSourceOutcome.FAILED
    assert failed.error
    assert "degradada" in client.get(f"/topics/{topic.id}").text

    failing.respond(200, text=rss([]))
    _collect(client, topic, csrf_token)
    db_session.expire_all()
    source = db_session.scalars(select(Source).where(Source.name == "Fuente a.example")).one()
    assert (source.status, source.consecutive_failures) == (SourceStatus.ACTIVE, 0)


def test_recogida_manual_simultanea_responde_409(
    client: TestClient, db_session: Session, csrf_token: str, engine: Engine
) -> None:
    topic = _make_topic(client, db_session, csrf_token)
    with engine.connect() as other:
        other.execute(
            text("select pg_advisory_lock(:ns, :topic)"), {"ns": LOCK_NAMESPACE, "topic": topic.id}
        )
        try:
            response = _collect(client, topic, csrf_token)
        finally:
            other.execute(
                text("select pg_advisory_unlock(:ns, :topic)"),
                {"ns": LOCK_NAMESPACE, "topic": topic.id},
            )
    assert response.status_code == 409


def test_sin_umbrales_calibrados_no_se_proponen_senales(
    client: TestClient, db_session: Session, csrf_token: str, respx_mock: respx.MockRouter
) -> None:
    topic = _make_topic(client, db_session, csrf_token)
    _robots(respx_mock)
    for host in HOSTS:
        _serve(respx_mock, host, [])

    _collect(client, topic, csrf_token)

    assert _last_run(db_session, topic).signals_status == SignalsStatus.SKIPPED_UNCALIBRATED


def test_pagina_de_documentos_del_tema(
    client: TestClient,
    db_session: Session,
    csrf_token: str,
    respx_mock: respx.MockRouter,
    load_fixture: Callable[[str], object],
) -> None:
    topic = _make_topic(client, db_session, csrf_token)
    _robots(respx_mock)
    _serve(respx_mock, "a.example", [Item("Nota FP10", "https://a.example/1", 1, summary="Breve.")])
    respx_mock.get("https://a.example/1").respond(
        200, html=article_page("Nota FP10", [RELEVANT, "Second paragraph."])
    )
    _serve(respx_mock, "b.example", [])
    _serve(respx_mock, "c.example", [])

    _collect(client, topic, csrf_token)

    page = client.get(f"/topics/{topic.id}/documents").text
    assert "Nota FP10" in page
    assert "https://a.example/1" in page
    assert "Framework Programme" in page


def test_texto_con_bytes_nul_se_guarda_limpio(
    client: TestClient, db_session: Session, csrf_token: str, respx_mock: respx.MockRouter
) -> None:
    """Caso real del Federal Register: PostgreSQL no admite NUL en campos de texto."""
    topic = _make_topic(client, db_session, csrf_token)
    _robots(respx_mock)
    _serve(
        respx_mock,
        "a.example",
        [Item("FP10\x00", "https://a.example/1", 1, content=f"<p>{RELEVANT}\x00 Fin.</p>")],
    )
    _serve(respx_mock, "b.example", [])
    _serve(respx_mock, "c.example", [])

    assert _collect(client, topic, csrf_token).status_code == 303

    doc = db_session.scalars(select(Document)).one()
    assert "\x00" not in doc.content
    assert "\x00" not in doc.title


def test_tras_editar_el_tema_se_revisa_de_nuevo_todo_el_periodo_inicial(
    client: TestClient, db_session: Session, csrf_token: str, respx_mock: respx.MockRouter
) -> None:
    """Al ampliar el periodo o cambiar palabras clave, la siguiente recogida revisa la ventana
    completa con la configuración nueva (la deduplicación evita repetidos)."""
    topic = _make_topic(client, db_session, csrf_token)
    _robots(respx_mock)
    _serve(
        respx_mock,
        "a.example",
        [
            Item("Reciente", "https://a.example/1", 5, content=f"<p>{RELEVANT}</p>"),
            Item("Antigua", "https://a.example/2", 60, content=f"<p>{RELEVANT} Antigua.</p>"),
            Item(
                "I+i", "https://a.example/3", 5, content="<p>New research and innovation calls.</p>"
            ),
        ],
    )
    _serve(respx_mock, "b.example", [])
    _serve(respx_mock, "c.example", [])
    _collect(client, topic, csrf_token)
    assert db_session.scalar(select(func.count()).select_from(Document)) == 1

    source_ids = [s.id for s in topic.sources]
    edited = client.post(
        f"/topics/{topic.id}",
        data=topic_form(
            csrf_token,
            source_ids,
            name="Programa Marco",
            keywords_es="Programa Marco",
            keywords_en="Framework Programme, research and innovation",
            initial_window_days="90",
        ),
        follow_redirects=False,
    )
    assert edited.status_code == 303
    _collect(client, topic, csrf_token)

    urls = {d.url for d in db_session.scalars(select(Document))}
    assert urls == {"https://a.example/1", "https://a.example/2", "https://a.example/3"}
    second = _by_source(_last_run(db_session, topic))["a.example"]
    assert (second.saved, second.discarded_duplicate) == (2, 1)


def test_tras_editar_una_fuente_esa_fuente_revisa_de_nuevo_todo_el_periodo_inicial(
    client: TestClient, db_session: Session, csrf_token: str, respx_mock: respx.MockRouter
) -> None:
    """Caso real del Federal Register: al cambiar la URL de una fuente (un filtro nuevo), la
    siguiente recogida revisa con ella todo el periodo inicial; las demás fuentes reanudan."""
    topic = _make_topic(client, db_session, csrf_token, window="90")
    _robots(respx_mock)
    old_b = Item("Antigua B", "https://b.example/2", 60, content=f"<p>{RELEVANT} B.</p>")
    _serve(respx_mock, "a.example", [])
    _serve(respx_mock, "b.example", [])
    _serve(respx_mock, "c.example", [])
    _collect(client, topic, csrf_token)

    source_a = next(s for s in topic.sources if s.name == "Fuente a.example")
    edited = client.post(
        f"/sources/{source_a.id}",
        data=source_form(
            csrf_token,
            name="Fuente a.example",
            homepage_url="https://a.example/",
            channel_url="https://a.example/filtrado.xml",
        ),
        follow_redirects=False,
    )
    assert edited.status_code == 303, edited.text
    respx_mock.get("https://a.example/filtrado.xml").respond(
        200,
        text=rss([Item("Antigua A", "https://a.example/2", 60, content=f"<p>{RELEVANT}</p>")]),
    )
    _serve(respx_mock, "b.example", [old_b])
    _collect(client, topic, csrf_token)

    urls = {d.url for d in db_session.scalars(select(Document))}
    assert urls == {"https://a.example/2"}
