"""Traducción de un conjunto de escenarios validado (T087; FR-026a; contracts/llm-outputs.md §6).

El modelo (propósito `translate_scenarios`) propone la traducción como borrador; el analista la
revisa, la edita con las mismas rutas que cualquier conjunto y la valida. Un informe en otro
idioma solo usa una traducción validada; si no la hay, el informe se bloquea sin llamar al
modelo. Anthropic se simula en su frontera HTTP.
"""

from __future__ import annotations

import json
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from atalaya.config import Purpose
from atalaya.db.models import (
    Level,
    ModelCall,
    ModelCallOutcome,
    Report,
    ReportSnapshot,
    ScenarioSet,
    ScenarioSetStatus,
)
from tests.conftest import AnthropicMock
from tests.integration.us5_helpers import (
    ReportWorld,
    claim,
    generate,
    llm,
    sid,
)


def _translation_body(w: ReportWorld, assumptions: int = 1) -> dict[str, Any]:
    return {
        "focal_question": "How will public AI be governed until 2030? (World)",
        "axis_a_name": "Regulatory pressure",
        "axis_b_name": "Technological capacity",
        "axis_a_pole_1": "More stringency",
        "axis_a_pole_2": "Simplification",
        "axis_b_pole_1": "Dependence",
        "axis_b_pole_2": "Sovereignty",
        "scenarios": [
            {
                "pole_a": sc.pole_a,
                "pole_b": sc.pole_b,
                "name": f"World {sc.pole_a}{sc.pole_b}",
                "narrative": f"Narrative of world {sc.pole_a}{sc.pole_b}.",
                "logic": f"Logic of world {sc.pole_a}{sc.pole_b}.",
                "implications": f"Implications of world {sc.pole_a}{sc.pole_b}.",
                "plausibility_justification": f"Justification of world {sc.pole_a}{sc.pole_b}.",
                "assumptions": [
                    f"Assumption {i} of world {sc.pole_a}{sc.pole_b}." for i in range(assumptions)
                ],
                "signposts": [
                    {
                        "observable": f"Observable of world {sc.pole_a}{sc.pole_b}",
                        "threshold": "More than 3 cases a year",
                        "tracking_source": "Official Journal",
                    }
                ],
            }
            for sc in w.scenario_set.scenarios
        ],
    }


def _message(body: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": "msg_test",
        "type": "message",
        "role": "assistant",
        "model": "claude-sonnet-5-5",
        "content": [{"type": "text", "text": json.dumps(body)}],
        "stop_reason": "end_turn",
        "stop_sequence": None,
        "usage": {"input_tokens": 7000, "output_tokens": 7000},
    }


def _translate(
    client: TestClient, scenario_set: ScenarioSet, csrf: str, language: str = "en"
) -> Any:
    return client.post(
        f"/scenario-sets/{scenario_set.id}/translations",
        data={"csrf_token": csrf, "language": language},
        follow_redirects=False,
    )


def _translations(session: Session, source: ScenarioSet) -> list[ScenarioSet]:
    session.expire_all()
    return list(
        session.scalars(
            select(ScenarioSet)
            .where(ScenarioSet.translation_of_id == source.id)
            .order_by(ScenarioSet.id)
        )
    )


def _last_call(session: Session) -> ModelCall:
    call = session.scalar(select(ModelCall).order_by(ModelCall.id.desc()))
    assert call is not None
    return call


# --- Traducción como borrador ---------------------------------------------------------------


def test_traduce_un_conjunto_validado_como_borrador(
    app: FastAPI,
    client: TestClient,
    db_session: Session,
    csrf_token: str,
    anthropic_mock: AnthropicMock,
) -> None:
    w = ReportWorld(db_session)
    app.state.anthropic_client = anthropic_mock.client()
    anthropic_mock.respond_with(lambda _b: _message(_translation_body(w)))

    response = _translate(client, w.scenario_set, csrf_token)

    assert response.status_code == 303, response.text
    [t] = _translations(db_session, w.scenario_set)
    assert response.headers["location"] == f"/scenario-sets/{t.id}"
    assert t.language == "en" and t.status == ScenarioSetStatus.DRAFT
    assert t.topic_id == w.topic.id and t.horizon_year == 2030
    assert (t.axis_a_driver_id, t.axis_b_driver_id) == (w.axis_a.id, w.axis_b.id)
    assert t.focal_question == "How will public AI be governed until 2030? (World)"
    assert (t.axis_a_label, t.axis_b_label) == ("Regulatory pressure", "Technological capacity")
    assert t.axis_b_pole_2 == "Sovereignty"
    by_poles = {(sc.pole_a, sc.pole_b): sc for sc in w.scenario_set.scenarios}
    for sc in t.scenarios:
        source = by_poles[(sc.pole_a, sc.pole_b)]
        assert sc.name == f"World {sc.pole_a}{sc.pole_b}"
        assert sc.narrative == f"Narrative of world {sc.pole_a}{sc.pole_b}."
        # La plausibilidad la decidió el analista en el original: se conserva, no se inventa.
        assert sc.plausibility == source.plausibility == Level.MEDIUM
        assert sc.plausibility_justification == f"Justification of world {sc.pole_a}{sc.pole_b}."
        assert [a.confidence for a in sc.assumptions] == [a.confidence for a in source.assumptions]
        assert sc.signposts[0].tracking_source == "Official Journal"
        assert [g.is_key for g in sc.signposts] == [g.is_key for g in source.signposts]
        assert [s.id for s in sc.signals] == [s.id for s in source.signals]

    call = _last_call(db_session)
    assert call.purpose == Purpose.TRANSLATE == "translate_scenarios"
    assert call.model == "claude-sonnet-5-5"
    assert call.outcome == ModelCallOutcome.OK and t.model_call_id == call.id
    sent = anthropic_mock.last_json()
    user = str(sent["messages"][0]["content"])
    assert "<conjunto_no_fiable>" in user and "Narrativa del escenario Mundo 11." in user
    assert "inglés" in str(sent["system"])

    page = client.get(f"/scenario-sets/{t.id}").text
    assert "World 11" in page and "Regulatory pressure" in page
    assert "Traducción al inglés" in page and f"/scenario-sets/{w.scenario_set.id}" in page
    source_page = client.get(f"/scenario-sets/{w.scenario_set.id}").text
    assert f"/scenario-sets/{t.id}" in source_page


def test_solo_se_traduce_un_conjunto_validado_original_a_otro_idioma(
    app: FastAPI,
    client: TestClient,
    db_session: Session,
    csrf_token: str,
    anthropic_mock: AnthropicMock,
) -> None:
    """Sin llamada al modelo: borrador, mismo idioma, idioma no admitido, traducción de una
    traducción o traducción ya existente."""
    w = ReportWorld(db_session)
    app.state.anthropic_client = anthropic_mock.client()
    existing = w.make_translation(ScenarioSetStatus.DRAFT)

    cases = [
        (w.draft_set, "en", "Solo se traduce un conjunto validado."),
        (w.scenario_set, "es", "El conjunto ya está en ese idioma."),
        (w.scenario_set, "fr", "Elige el idioma de la traducción: español o inglés."),
        (existing, "es", "Una traducción no se vuelve a traducir: traduce el conjunto original."),
        (w.scenario_set, "en", "Este conjunto ya tiene una traducción a ese idioma."),
    ]
    for scenario_set, language, expected in cases:
        response = _translate(client, scenario_set, csrf_token, language)
        assert response.status_code == 422, (language, response.text)
        assert expected in response.text, expected
    assert anthropic_mock.requests == []
    assert [t.id for t in _translations(db_session, w.scenario_set)] == [existing.id]


def test_respuesta_con_otra_estructura_no_guarda_nada(
    app: FastAPI,
    client: TestClient,
    db_session: Session,
    csrf_token: str,
    anthropic_mock: AnthropicMock,
) -> None:
    """Un supuesto de más o de menos rompe la correspondencia con el original."""
    w = ReportWorld(db_session)
    app.state.anthropic_client = anthropic_mock.client()
    anthropic_mock.respond_with(lambda _b: _message(_translation_body(w, assumptions=2)))

    response = _translate(client, w.scenario_set, csrf_token)

    assert response.status_code == 503
    assert "No se ha podido traducir el conjunto" in response.text
    assert _translations(db_session, w.scenario_set) == []
    call = _last_call(db_session)
    assert call.outcome == ModelCallOutcome.ERROR
    assert call.error is not None and call.error.startswith("invalid_structure")


def test_modelo_no_disponible_devuelve_503_y_no_guarda_nada(
    app: FastAPI,
    client: TestClient,
    db_session: Session,
    csrf_token: str,
    anthropic_mock: AnthropicMock,
) -> None:
    w = ReportWorld(db_session)
    app.state.anthropic_client = anthropic_mock.client()
    anthropic_mock.fail_to_connect()

    response = _translate(client, w.scenario_set, csrf_token)

    assert response.status_code == 503
    assert _translations(db_session, w.scenario_set) == []
    call = _last_call(db_session)
    assert call.purpose == Purpose.TRANSLATE and call.outcome == ModelCallOutcome.ERROR


# --- Revisión del analista ------------------------------------------------------------------


def test_el_analista_edita_y_valida_la_traduccion(
    client: TestClient, db_session: Session, csrf_token: str
) -> None:
    w = ReportWorld(db_session)
    t = w.make_translation(ScenarioSetStatus.DRAFT)
    url = f"/scenario-sets/{t.id}"

    saved = client.post(
        url,
        data={
            "csrf_token": csrf_token,
            "focal_question": "How will AI in public administration be governed by 2030?",
            "axis_a_label": "Regulatory pressure on AI",
            "axis_b_label": "Technological capacity",
            "axis_a_pole_1": "More stringency",
            "axis_a_pole_2": "Simplification",
            "axis_b_pole_1": "Dependence",
            "axis_b_pole_2": "Sovereign infrastructure",
        },
        follow_redirects=False,
    )
    assert saved.status_code == 303
    db_session.expire_all()
    assert t.focal_question == "How will AI in public administration be governed by 2030?"
    assert t.axis_a_label == "Regulatory pressure on AI"
    assert t.axis_b_pole_2 == "Sovereign infrastructure"

    scenario = t.scenarios[0]
    form = {
        "csrf_token": csrf_token,
        "name": "Strict and dependent",
        "narrative": "A corrected narrative.",
        "logic": "A corrected logic.",
        "implications": "",
        "plausibility": "medium",
        "plausibility_justification": "A corrected justification.",
    }
    # La plausibilidad la decide el analista en el conjunto original.
    changed = client.post(f"/scenarios/{scenario.id}", data={**form, "plausibility": "high"})
    assert changed.status_code == 422
    assert "La plausibilidad se decide en el conjunto original" in changed.text
    edited = client.post(f"/scenarios/{scenario.id}", data=form, follow_redirects=False)
    assert edited.status_code in (200, 303)
    db_session.expire_all()
    assert scenario.name == "Strict and dependent" and scenario.plausibility == Level.MEDIUM

    validated = client.post(
        f"{url}/validate", data={"csrf_token": csrf_token}, follow_redirects=False
    )
    assert validated.status_code == 303
    db_session.expire_all()
    assert t.status == ScenarioSetStatus.VALIDATED


# --- Informe en otro idioma -----------------------------------------------------------------


def _english_claims(w: ReportWorld) -> list[dict[str, Any]]:
    return [
        claim("summary", "Brussels unveiled the regulation.", "fact", [[sid(w.d1, 1)]]),
        claim("drivers", "Regulatory pressure dominates.", "judgment", confidence="high"),
    ]


def test_informe_en_ingles_sin_traduccion_validada_se_bloquea_sin_llamar_al_modelo(
    app: FastAPI,
    client: TestClient,
    db_session: Session,
    csrf_token: str,
    anthropic_mock: AnthropicMock,
) -> None:
    w = ReportWorld(db_session)
    llm(app, anthropic_mock, _english_claims(w))

    missing = generate(client, w, csrf_token, language="en")
    assert missing.status_code == 422
    assert "Un informe en inglés necesita una traducción validada del conjunto" in missing.text

    w.make_translation(ScenarioSetStatus.DRAFT)
    draft = generate(client, w, csrf_token, language="en")
    assert draft.status_code == 422
    assert "La traducción al inglés de este conjunto está en borrador" in draft.text

    assert anthropic_mock.requests == []
    assert w.reports() == []


def test_informe_en_ingles_usa_la_traduccion_validada(
    app: FastAPI,
    client: TestClient,
    db_session: Session,
    csrf_token: str,
    anthropic_mock: AnthropicMock,
) -> None:
    w = ReportWorld(db_session)
    t = w.make_translation()
    llm(app, anthropic_mock, _english_claims(w))

    response = generate(client, w, csrf_token, language="en")

    assert response.status_code == 303, response.text
    [report] = w.reports()
    assert report.scenario_set_id == t.id
    user = str(anthropic_mock.last_json()["messages"][0]["content"])
    assert "How will public AI be governed until 2030?" in user
    assert "¿Cómo se gobernará la IA pública" not in user
    snapshot = db_session.get(ReportSnapshot, report.snapshot_id)
    assert snapshot is not None
    s = snapshot.payload["scenario_set"]
    assert s["id"] == t.id and s["language"] == "en" and s["translation_of_id"] == w.scenario_set.id
    assert s["axis_a"]["name"] == "Regulatory pressure"
    assert s["scenarios"][0]["name"] == "World 11"

    md = client.get(f"/reports/{report.id}/export.md").text
    assert "World 11" in md and "Regulatory pressure" in md
    for spanish in ("Mundo 11", "Narrativa del escenario", "Presión regulatoria"):
        assert spanish not in md, spanish

    # El informe en español sigue usando el conjunto original.
    llm(app, anthropic_mock, _english_claims(w))
    assert generate(client, w, csrf_token, language="es").status_code == 303
    spanish: Report = w.reports()[-1]
    assert spanish.scenario_set_id == w.scenario_set.id
