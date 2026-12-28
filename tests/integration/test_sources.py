"""T032: alta y edición de fuentes (spec.md, Historia 1, escenarios 3–5; FR-003)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from atalaya.db.models import Channel, LicenseStatus, Reliability, Source, SourceStatus
from tests.integration.us1_helpers import create_source, source_form


def _source(session: Session, name: str) -> Source:
    return session.scalars(select(Source).where(Source.name == name)).one()


def test_fuente_rss_completa_se_guarda_con_su_canal(
    client: TestClient, db_session: Session, csrf_token: str
) -> None:
    before = datetime.now(UTC)
    create_source(client, db_session, csrf_token)

    source = _source(db_session, "Comisión Europea, noticias de I+D")
    assert source.channel == Channel.RSS
    assert source.channel_url == "https://research-and-innovation.ec.europa.eu/node/2/rss_en"
    assert source.language == "en"
    assert source.license_status == LicenseStatus.KNOWN
    assert source.license == "CC BY 4.0"
    assert source.reliability == Reliability.B
    assert source.status == SourceStatus.ACTIVE
    assert source.consecutive_failures == 0
    assert source.tos_confirmed_at is not None
    assert before - timedelta(seconds=5) <= source.tos_confirmed_at
    assert "Comisión Europea, noticias de I+D" in client.get("/sources").text


def test_fuente_sin_fiabilidad_o_sin_idioma_se_rechaza(
    client: TestClient, db_session: Session, csrf_token: str
) -> None:
    no_reliability = client.post("/sources", data=source_form(csrf_token, reliability=None))
    no_language = client.post("/sources", data=source_form(csrf_token, language=""))
    bad_language = client.post("/sources", data=source_form(csrf_token, language="español"))

    assert no_reliability.status_code == 422
    assert "Indica la fiabilidad de la fuente (A–F)" in no_reliability.text
    assert no_language.status_code == 422
    assert "Indica el idioma de la fuente" in no_language.text
    assert bad_language.status_code == 422
    assert "código de dos letras" in bad_language.text
    assert db_session.scalars(select(Source)).first() is None


def test_licencia_desconocida_se_acepta_y_se_muestra(
    client: TestClient, db_session: Session, csrf_token: str
) -> None:
    create_source(
        client, db_session, csrf_token, name="Granma", license_status="unknown", license=""
    )

    source = _source(db_session, "Granma")
    assert source.license_status == LicenseStatus.UNKNOWN
    assert source.license is None
    listing = client.get("/sources").text
    assert "Granma" in listing
    assert "desconocida" in listing


def test_licencia_conocida_sin_texto_se_rechaza(client: TestClient, csrf_token: str) -> None:
    response = client.post("/sources", data=source_form(csrf_token, license=""))
    assert response.status_code == 422
    assert "Escribe la licencia o márcala como desconocida" in response.text


def test_canal_api_exige_mapeo_valido(
    client: TestClient, db_session: Session, csrf_token: str
) -> None:
    api = {
        "name": "Federal Register",
        "channel": "api",
        "channel_url": "https://www.federalregister.gov/api/v1/documents.json",
        "license_status": "known",
        "license": "Dominio público",
    }
    missing = client.post("/sources", data=source_form(csrf_token, **api, api_mapping=""))
    not_json = client.post("/sources", data=source_form(csrf_token, **api, api_mapping="{x"))
    incomplete = client.post(
        "/sources", data=source_form(csrf_token, **api, api_mapping='{"list_path": "results"}')
    )
    assert missing.status_code == 422
    assert "El canal API necesita su mapeo de campos" in missing.text
    assert not_json.status_code == 422
    assert "no es un JSON válido" in not_json.text
    assert incomplete.status_code == 422
    assert "title" in incomplete.text

    mapping = (
        '{"list_path": "results", "title": "title", "content": "abstract",'
        ' "url": "html_url", "published": "publication_date",'
        ' "full_text_url": "raw_text_url"}'
    )
    create_source(client, db_session, csrf_token, **api, api_mapping=mapping)
    source = _source(db_session, "Federal Register")
    assert source.channel == Channel.API
    assert source.api_mapping is not None
    assert source.api_mapping["list_path"] == "results"
    assert source.api_mapping["full_text_url"] == "raw_text_url"


def test_urls_no_http_se_rechazan(client: TestClient, csrf_token: str) -> None:
    response = client.post(
        "/sources", data=source_form(csrf_token, channel_url="ftp://ejemplo.org/rss")
    )
    assert response.status_code == 422
    assert "URL http o https" in response.text


def test_condiciones_de_uso_sin_confirmar_se_guardan_sin_fecha(
    client: TestClient, db_session: Session, csrf_token: str
) -> None:
    create_source(client, db_session, csrf_token, name="EARTO", tos_confirmed=None)
    assert _source(db_session, "EARTO").tos_confirmed_at is None


def test_editar_fuente_conserva_la_fecha_de_confirmacion(
    client: TestClient, db_session: Session, csrf_token: str
) -> None:
    source_id = create_source(client, db_session, csrf_token)
    first = _source(db_session, "Comisión Europea, noticias de I+D").tos_confirmed_at

    response = client.post(
        f"/sources/{source_id}",
        data=source_form(csrf_token, reliability="A"),
        follow_redirects=False,
    )

    assert response.status_code == 303
    db_session.expire_all()
    source = _source(db_session, "Comisión Europea, noticias de I+D")
    assert source.reliability == Reliability.A
    assert source.tos_confirmed_at == first
    assert client.get(f"/sources/{source_id}/edit").status_code == 200

    client.post(f"/sources/{source_id}", data=source_form(csrf_token, tos_confirmed=None))
    db_session.expire_all()
    assert _source(db_session, "Comisión Europea, noticias de I+D").tos_confirmed_at is None
