"""T031: Historia 1, escenarios 1–4 y 7–9 (spec.md), por las rutas reales."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from atalaya.db.models import Topic
from tests.integration.us1_helpers import create_sources, topic_form


def _topic(session: Session, name: str) -> Topic:
    return session.scalars(select(Topic).where(Topic.name == name)).one()


def test_tema_con_cuatro_fuentes_se_guarda_y_aparece_en_la_lista(
    client: TestClient, db_session: Session, csrf_token: str
) -> None:
    sources = create_sources(client, db_session, csrf_token, 4)

    response = client.post("/topics", data=topic_form(csrf_token, sources), follow_redirects=False)

    assert response.status_code == 303
    topic = _topic(db_session, "IA en la administración pública")
    assert response.headers["location"] == f"/topics/{topic.id}"
    assert sorted(s.id for s in topic.sources) == sorted(sources)
    assert topic.regions == ["UE", "España", "Reino Unido"]
    assert topic.horizon_year == 2030
    assert {(k.language, k.term) for k in topic.keywords} == {
        ("es", "inteligencia artificial"),
        ("es", "administración pública"),
        ("en", "artificial intelligence"),
        ("en", "public sector"),
    }
    assert "IA en la administración pública" in client.get("/").text
    detail = client.get(f"/topics/{topic.id}").text
    assert "artificial intelligence" in detail
    assert "Fuente en 0" in detail


def test_tema_con_dos_o_siete_fuentes_se_rechaza(
    client: TestClient, db_session: Session, csrf_token: str
) -> None:
    sources = create_sources(client, db_session, csrf_token, 7)

    for chosen in (sources[:2], sources):
        response = client.post("/topics", data=topic_form(csrf_token, chosen))
        assert response.status_code == 422
        assert "entre 3 y 6 fuentes" in response.text

    assert db_session.scalars(select(Topic)).first() is None


def test_tema_sin_palabra_clave_en_espanol_o_en_ingles_se_rechaza(
    client: TestClient, db_session: Session, csrf_token: str
) -> None:
    sources = create_sources(client, db_session, csrf_token, 3)

    no_es = client.post("/topics", data=topic_form(csrf_token, sources, keywords_es=""))
    no_en = client.post("/topics", data=topic_form(csrf_token, sources, keywords_en="  "))

    assert no_es.status_code == 422
    assert "al menos una palabra clave en español" in no_es.text
    assert no_en.status_code == 422
    assert "al menos una palabra clave en inglés" in no_en.text


def test_palabras_clave_en_frances_se_aceptan_si_alguna_fuente_es_francesa(
    client: TestClient, db_session: Session, csrf_token: str
) -> None:
    sources = create_sources(client, db_session, csrf_token, 2) + create_sources(
        client, db_session, csrf_token, 1, language="fr"
    )

    response = client.post(
        "/topics",
        data=topic_form(
            csrf_token,
            sources,
            name="Movimientos de EE. UU. respecto a Cuba",
            keywords_other="fr: embargo américain, Cuba",
        ),
        follow_redirects=False,
    )

    assert response.status_code == 303
    topic = _topic(db_session, "Movimientos de EE. UU. respecto a Cuba")
    assert {(k.language, k.term) for k in topic.keywords if k.language == "fr"} == {
        ("fr", "embargo américain"),
        ("fr", "Cuba"),
    }


def test_palabras_clave_en_un_idioma_sin_fuente_se_rechazan(
    client: TestClient, db_session: Session, csrf_token: str
) -> None:
    sources = create_sources(client, db_session, csrf_token, 3)

    response = client.post(
        "/topics", data=topic_form(csrf_token, sources, keywords_other="fr: embargo")
    )

    assert response.status_code == 422
    assert "fr" in response.text
    assert "Idiomas admitidos: en, es" in response.text


def test_periodo_inicial_es_30_por_defecto_y_90_si_se_indica(
    client: TestClient, db_session: Session, csrf_token: str
) -> None:
    sources = create_sources(client, db_session, csrf_token, 3)

    client.post("/topics", data=topic_form(csrf_token, sources, name="Tema A"))
    client.post(
        "/topics", data=topic_form(csrf_token, sources, name="Tema B", initial_window_days="90")
    )

    assert _topic(db_session, "Tema A").initial_window_days == 30
    assert _topic(db_session, "Tema B").initial_window_days == 90


def test_datos_del_tema_no_validos_se_rechazan_con_el_campo(
    client: TestClient, db_session: Session, csrf_token: str
) -> None:
    sources = create_sources(client, db_session, csrf_token, 3)

    cases = {
        "horizon_year": ("2019", "El horizonte no puede ser anterior"),
        "initial_window_days": ("400", "entre 1 y 365 días"),
        "name": ("", "El nombre es obligatorio"),
        "description": ("", "La descripción es obligatoria"),
    }
    for field, (value, message) in cases.items():
        response = client.post("/topics", data=topic_form(csrf_token, sources, **{field: value}))
        assert response.status_code == 422, field
        assert message in response.text, field


def test_nombre_de_tema_repetido_se_rechaza(
    client: TestClient, db_session: Session, csrf_token: str
) -> None:
    sources = create_sources(client, db_session, csrf_token, 3)
    client.post("/topics", data=topic_form(csrf_token, sources))

    response = client.post("/topics", data=topic_form(csrf_token, sources))

    assert response.status_code == 422
    assert "Ya existe un tema con ese nombre" in response.text


def test_editar_un_tema_cambia_sus_datos_y_sus_fuentes(
    client: TestClient, db_session: Session, csrf_token: str
) -> None:
    sources = create_sources(client, db_session, csrf_token, 5)
    client.post("/topics", data=topic_form(csrf_token, sources[:3]))
    topic = _topic(db_session, "IA en la administración pública")

    response = client.post(
        f"/topics/{topic.id}",
        data=topic_form(csrf_token, sources[1:5], horizon_year="2035", keywords_es="IA"),
        follow_redirects=False,
    )

    assert response.status_code == 303
    db_session.expire_all()
    topic = _topic(db_session, "IA en la administración pública")
    assert topic.horizon_year == 2035
    assert sorted(s.id for s in topic.sources) == sorted(sources[1:5])
    assert {k.term for k in topic.keywords if k.language == "es"} == {"IA"}
    assert client.get(f"/topics/{topic.id}/edit").status_code == 200


def test_tema_inexistente_responde_404(client: TestClient) -> None:
    assert client.get("/topics/999999").status_code == 404
