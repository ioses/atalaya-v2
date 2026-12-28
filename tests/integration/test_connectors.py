"""T040: conectores RSS/Atom y API JSON (contracts/connectors.md)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import httpx
import pytest
import respx

from atalaya.db.models import Channel
from atalaya.ingest.connectors.base import ConnectorError
from atalaya.ingest.connectors.feed import FeedConnector
from atalaya.ingest.connectors.json_api import JsonApiConnector
from atalaya.ingest.robots import RobotsPolicy
from tests.integration.feeds import Item, article_page, atom, date_days_ago, rss

FEED = "https://fuente.example/rss.xml"
LONG = (
    "The Commission presented its proposal for the next research Framework Programme. "
    "Member States will discuss the budget in the coming months. " * 3
)


def _source(**kw: object) -> SimpleNamespace:
    base = {"channel": Channel.RSS, "channel_url": FEED, "language": "en", "api_mapping": None}
    base.update(kw)
    return SimpleNamespace(**base)


def _connectors() -> tuple[FeedConnector, JsonApiConnector]:
    client = httpx.Client()
    policy = RobotsPolicy(client, user_agent="AtalayaBot/test")
    return FeedConnector(client, policy), JsonApiConnector(client, policy)


def _since(days: int) -> datetime:
    return datetime.now(UTC) - timedelta(days=days)


@pytest.fixture(autouse=True)
def _robots(respx_mock: respx.MockRouter) -> None:
    respx_mock.get("https://fuente.example/robots.txt").respond(
        200, text="User-agent: *\nDisallow: /privado/\n"
    )
    respx_mock.get("https://api.example/robots.txt").respond(404)


def test_rss_con_contenido_completo_no_descarga_la_pagina(respx_mock: respx.MockRouter) -> None:
    respx_mock.get(FEED).respond(
        200,
        text=rss(
            [
                Item(
                    "Propuesta FP10",
                    "https://fuente.example/n/1",
                    2,
                    summary="Resumen",
                    content=f"<p>{LONG}</p>",
                )
            ]
        ),
    )
    feed, _ = _connectors()

    result = feed.fetch(_source(), since=_since(30))

    [item] = result.items
    assert item.title == "Propuesta FP10"
    assert item.url == "https://fuente.example/n/1"
    assert "next research Framework Programme" in item.content
    assert "<p>" not in item.content
    assert item.language == "en"
    assert item.published_at is not None


def test_rss_solo_con_resumen_extrae_el_texto_de_la_pagina(respx_mock: respx.MockRouter) -> None:
    respx_mock.get(FEED).respond(
        200, text=rss([Item("Nota", "https://fuente.example/n/2", 1, summary="Breve.")])
    )
    respx_mock.get("https://fuente.example/n/2").respond(
        200, html=article_page("Nota", [LONG, "Second paragraph of the article."])
    )
    feed, _ = _connectors()

    [item] = feed.fetch(_source(), since=_since(30)).items

    assert "Member States will discuss the budget" in item.content
    assert "Second paragraph of the article." in item.content
    assert "Contacto" not in item.content


def test_pagina_prohibida_por_robots_no_se_descarga(respx_mock: respx.MockRouter) -> None:
    page = respx_mock.get("https://fuente.example/privado/3")
    respx_mock.get(FEED).respond(
        200,
        text=rss([Item("Privada", "https://fuente.example/privado/3", 1, summary="Resumen.")]),
    )
    feed, _ = _connectors()

    result = feed.fetch(_source(), since=_since(30))

    assert page.call_count == 0
    assert result.blocked_by_robots == 1
    assert [i.content for i in result.items] == ["Resumen."]


def test_atom_idioma_fecha_y_filtro_since(respx_mock: respx.MockRouter) -> None:
    respx_mock.get(FEED).respond(
        200,
        text=atom(
            [
                Item("Reciente", "https://fuente.example/a/1", 3, content=f"<p>{LONG}</p>"),
                Item("Antigua", "https://fuente.example/a/2", 60, content=f"<p>{LONG}</p>"),
            ]
        ),
    )
    feed, _ = _connectors()

    result = feed.fetch(_source(language="es"), since=_since(30))

    assert [i.title for i in result.items] == ["Reciente"]
    assert result.items[0].language == "en"
    assert result.oldest_available_at is not None
    assert result.oldest_available_at < _since(59)


def test_elemento_sin_fecha_se_incluye_con_fecha_desconocida(
    respx_mock: respx.MockRouter,
) -> None:
    respx_mock.get(FEED).respond(
        200,
        text=rss([Item("Sin fecha", "https://fuente.example/n/4", None, content=f"<p>{LONG}</p>")]),
    )
    feed, _ = _connectors()

    [item] = feed.fetch(_source(), since=_since(30)).items

    assert item.published_at is None


def test_error_http_del_canal_es_error_del_conector(respx_mock: respx.MockRouter) -> None:
    respx_mock.get(FEED).respond(500)
    feed, _ = _connectors()
    with pytest.raises(ConnectorError):
        feed.fetch(_source(), since=_since(30))


def test_feed_ilegible_es_error_del_conector(respx_mock: respx.MockRouter) -> None:
    respx_mock.get(FEED).respond(200, text="<html>esto no es un feed</html>")
    feed, _ = _connectors()
    with pytest.raises(ConnectorError):
        feed.fetch(_source(), since=_since(30))


API = "https://api.example/v1/documents.json?term=Cuba"
MAPPING = {
    "list_path": "results",
    "title": "title",
    "content": "abstract",
    "url": "html_url",
    "published": "publication_date",
    "full_text_url": "raw_text_url",
}


def test_api_json_con_texto_completo(respx_mock: respx.MockRouter) -> None:
    respx_mock.get(API).respond(
        200,
        json={
            "results": [
                {
                    "title": "Cuban Assets Control Regulations",
                    "abstract": "Short abstract.",
                    "html_url": "https://api.example/documents/1",
                    "publication_date": date_days_ago(2),
                    "raw_text_url": "https://api.example/full/1.txt",
                },
                {
                    "title": "Old rule",
                    "abstract": "Old.",
                    "html_url": "https://api.example/documents/2",
                    "publication_date": date_days_ago(90),
                    "raw_text_url": "https://api.example/full/2.txt",
                },
            ]
        },
    )
    respx_mock.get("https://api.example/full/1.txt").respond(
        200,
        html="<html><body><pre>[Federal Register]\nThe Department of the Treasury amends "
        "the Cuban Assets Control Regulations &amp; related rules.</pre></body></html>",
    )
    old_text = respx_mock.get("https://api.example/full/2.txt")
    _, api = _connectors()

    result = api.fetch(
        _source(channel=Channel.API, channel_url=API, api_mapping=MAPPING), since=_since(30)
    )

    [item] = result.items
    assert item.title == "Cuban Assets Control Regulations"
    assert item.url == "https://api.example/documents/1"
    assert "amends the Cuban Assets Control Regulations & related rules." in item.content
    assert "Short abstract." not in item.content
    assert old_text.call_count == 0
    assert result.oldest_available_at is not None


def test_api_json_sin_texto_completo_usa_el_campo_de_contenido(
    respx_mock: respx.MockRouter,
) -> None:
    respx_mock.get(API).respond(
        200,
        json={
            "results": [
                {
                    "title": "T",
                    "abstract": "Abstract text.",
                    "html_url": "https://api.example/d/3",
                    "publication_date": date_days_ago(1),
                    "raw_text_url": "https://api.example/full/3.txt",
                }
            ]
        },
    )
    respx_mock.get("https://api.example/full/3.txt").respond(502)
    _, api = _connectors()

    [item] = api.fetch(
        _source(channel=Channel.API, channel_url=API, api_mapping=MAPPING), since=_since(30)
    ).items

    assert item.content == "Abstract text."


def test_api_json_respuesta_no_valida_es_error(respx_mock: respx.MockRouter) -> None:
    respx_mock.get(API).respond(200, json={"otra_cosa": []})
    _, api = _connectors()
    with pytest.raises(ConnectorError):
        api.fetch(
            _source(channel=Channel.API, channel_url=API, api_mapping=MAPPING), since=_since(30)
        )
