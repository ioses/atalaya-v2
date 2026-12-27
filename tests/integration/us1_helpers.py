"""Ayudas para los tests de la Historia 1: crear fuentes y temas por las rutas reales."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from atalaya.db.models import Source


def source_form(csrf_token: str, **overrides: Any) -> dict[str, Any]:
    form: dict[str, Any] = {
        "csrf_token": csrf_token,
        "name": "Comisión Europea, noticias de I+D",
        "homepage_url": "https://research-and-innovation.ec.europa.eu/",
        "channel": "rss",
        "channel_url": "https://research-and-innovation.ec.europa.eu/node/2/rss_en",
        "api_mapping": "",
        "language": "en",
        "license_status": "known",
        "license": "CC BY 4.0",
        "reliability": "B",
        "tos_confirmed": "on",
    }
    form.update(overrides)
    return {k: v for k, v in form.items() if v is not None}


def create_source(client: TestClient, session: Session, csrf_token: str, **overrides: Any) -> int:
    response = client.post(
        "/sources", data=source_form(csrf_token, **overrides), follow_redirects=False
    )
    assert response.status_code == 303, response.text
    name = overrides.get("name", "Comisión Europea, noticias de I+D")
    return session.scalars(select(Source.id).where(Source.name == name)).one()


def create_sources(
    client: TestClient, session: Session, csrf_token: str, count: int, language: str = "en"
) -> list[int]:
    return [
        create_source(
            client,
            session,
            csrf_token,
            name=f"Fuente {language} {i}",
            channel_url=f"https://fuente{i}.example/{language}/rss.xml",
            language=language,
        )
        for i in range(count)
    ]


def topic_form(csrf_token: str, source_ids: list[int], **overrides: Any) -> dict[str, Any]:
    fields: dict[str, Any] = {
        "csrf_token": csrf_token,
        "name": "IA en la administración pública",
        "description": "Adopción y supervisión de la IA en las administraciones públicas",
        "regions": "UE, España, Reino Unido",
        "horizon_year": "2030",
        "initial_window_days": "",
        "keywords_es": "inteligencia artificial\nadministración pública",
        "keywords_en": "artificial intelligence, public sector",
        "keywords_other": "",
    }
    fields.update(overrides)
    form = {k: v for k, v in fields.items() if v is not None}
    form["source_ids"] = [str(sid) for sid in source_ids]
    return form
