"""T028: página `GET /model-calls` con el registro de uso de modelos (FR-038)."""

from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from atalaya.config import Purpose
from atalaya.db.models import ModelCall, ModelCallOutcome


def test_lista_las_llamadas_con_todos_sus_datos(client: TestClient, db_session: Session) -> None:
    db_session.add_all(
        [
            ModelCall(
                provider="anthropic",
                model="claude-sonnet-5-5",
                effort="medium",
                purpose=Purpose.SIGNALS,
                input_tokens=1200,
                output_tokens=300,
                estimated_cost_usd=Decimal("0.0054"),
                related_type="collection_run",
                related_id=7,
                outcome=ModelCallOutcome.OK,
            ),
            ModelCall(
                provider="anthropic",
                model="claude-modelo-sin-precio",
                effort="high",
                purpose=Purpose.REPORT,
                input_tokens=10,
                output_tokens=5,
                estimated_cost_usd=None,
                related_type="report",
                related_id=3,
                outcome=ModelCallOutcome.REFUSAL,
                error="rechazo del modelo",
            ),
        ]
    )
    db_session.flush()

    page = client.get("/model-calls")

    assert page.status_code == 200
    html = page.text
    for expected in [
        "anthropic",
        "claude-sonnet-5-5",
        "medium",
        "Señales",
        "1200",
        "300",
        "0.0054",
        "collection_run",
        "7",
        "claude-modelo-sin-precio",
        "Informe",
        "desconocido",
        "rechazo",
    ]:
        assert expected in html, expected


def test_en_ingles_el_coste_sin_precio_aparece_como_unknown(
    client: TestClient, db_session: Session, csrf_token: str
) -> None:
    db_session.add(
        ModelCall(
            provider="anthropic",
            model="x",
            effort="low",
            purpose=Purpose.DRIVERS,
            input_tokens=None,
            output_tokens=None,
            estimated_cost_usd=None,
            related_type="topic",
            related_id=1,
            outcome=ModelCallOutcome.ERROR,
            error="sin red",
        )
    )
    db_session.flush()
    client.post("/lang", data={"lang": "en", "csrf_token": csrf_token})

    html = client.get("/model-calls").text

    assert "unknown" in html
    assert "Drivers" in html


def test_sin_llamadas_muestra_un_mensaje(client: TestClient) -> None:
    html = client.get("/model-calls").text
    assert "Todavía no hay llamadas registradas" in html
