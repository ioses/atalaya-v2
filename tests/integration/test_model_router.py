"""T025: routing por propósito, registro de llamadas y errores visibles (FR-037a, FR-038).

La API de Anthropic se simula solo en su frontera HTTP (`anthropic_mock`, transporte de
`httpx2`) con respuestas de `tests/fixtures/`. Ningún test llama a la API real.
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from atalaya.config import Purpose, Settings
from atalaya.db.models import ModelCall, ModelCallOutcome
from atalaya.llm.anthropic_provider import AnthropicProvider
from atalaya.llm.router import ModelRouter, ModelUnavailableError
from atalaya.llm.usage import PriceTable
from tests.conftest import AnthropicMock


class Eco(BaseModel):
    model_config = ConfigDict(extra="forbid")
    texto: str
    numero: int


def _router(settings: Settings, session: Session, mock: AnthropicMock) -> ModelRouter:
    return ModelRouter(
        settings=settings,
        provider=AnthropicProvider(mock.client()),
        session=session,
        prices=PriceTable.from_file(),
    )


def _message(load_fixture: Callable[[str], Any], **overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = load_fixture("anthropic/message_structured_ok.json")
    body.update(overrides)
    return body


def _calls(session: Session) -> list[ModelCall]:
    return list(session.scalars(select(ModelCall).order_by(ModelCall.id)))


def test_respuesta_correcta_devuelve_salida_validada_y_registra_la_llamada(
    settings: Settings,
    db_session: Session,
    anthropic_mock: AnthropicMock,
    load_fixture: Callable[[str], Any],
) -> None:
    anthropic_mock.respond(_message(load_fixture, model="claude-sonnet-5-5"))

    result = _router(settings, db_session, anthropic_mock).structured(
        Purpose.SIGNALS,
        system="sistema",
        user="usuario",
        schema=Eco,
        related_type="collection_run",
        related_id=7,
    )

    assert result.parsed == Eco(texto="hola", numero=3)
    sent = anthropic_mock.last_json()
    assert sent["model"] == "claude-sonnet-5-5"
    assert sent["output_config"]["effort"] == "medium"
    assert sent["output_config"]["format"]["type"] == "json_schema"
    assert set(sent["output_config"]["format"]["schema"]["properties"]) == {"texto", "numero"}
    for forbidden in ("tools", "temperature", "top_p", "fallbacks"):
        assert forbidden not in sent

    [call] = _calls(db_session)
    assert call.provider == "anthropic"
    assert call.model == "claude-sonnet-5-5"
    assert call.effort == "medium"
    assert call.purpose == Purpose.SIGNALS
    assert call.outcome == ModelCallOutcome.OK
    assert (call.input_tokens, call.output_tokens) == (1200, 300)
    # Sonnet 5.5: 2 USD/MTok de entrada y 10 USD/MTok de salida.
    assert call.estimated_cost_usd == Decimal("0.0054")
    assert (call.related_type, call.related_id) == ("collection_run", 7)
    assert result.model_call_id == call.id


def test_cada_proposito_usa_su_modelo(
    settings: Settings,
    db_session: Session,
    anthropic_mock: AnthropicMock,
    load_fixture: Callable[[str], Any],
) -> None:
    anthropic_mock.respond(_message(load_fixture))
    router = _router(settings, db_session, anthropic_mock)

    for purpose in (Purpose.DRIVERS, Purpose.SCENARIOS, Purpose.REPORT):
        router.structured(
            purpose, system="s", user="u", schema=Eco, related_type="topic", related_id=1
        )
        assert anthropic_mock.last_json()["model"] == "claude-opus-5-5"


@pytest.mark.parametrize(
    ("stop_reason", "outcome"),
    [("refusal", ModelCallOutcome.REFUSAL), ("max_tokens", ModelCallOutcome.MAX_TOKENS)],
)
def test_rechazo_o_limite_de_tokens_es_error_visible_y_queda_registrado(
    settings: Settings,
    db_session: Session,
    anthropic_mock: AnthropicMock,
    load_fixture: Callable[[str], Any],
    stop_reason: str,
    outcome: ModelCallOutcome,
) -> None:
    anthropic_mock.respond(
        _message(
            load_fixture,
            stop_reason=stop_reason,
            content=[{"type": "text", "text": "No puedo ayudar con eso."}],
        )
    )

    with pytest.raises(ModelUnavailableError):
        _router(settings, db_session, anthropic_mock).structured(
            Purpose.REPORT,
            system="s",
            user="u",
            schema=Eco,
            related_type="report",
            related_id=1,
        )

    [call] = _calls(db_session)
    assert call.outcome == outcome
    assert call.error is not None
    assert call.input_tokens == 1200


def test_error_de_conexion_es_error_visible_y_queda_registrado(
    settings: Settings, db_session: Session, anthropic_mock: AnthropicMock
) -> None:
    anthropic_mock.fail_to_connect()

    with pytest.raises(ModelUnavailableError):
        _router(settings, db_session, anthropic_mock).structured(
            Purpose.DRIVERS,
            system="s",
            user="u",
            schema=Eco,
            related_type="topic",
            related_id=1,
        )

    [call] = _calls(db_session)
    assert call.outcome == ModelCallOutcome.ERROR
    assert call.input_tokens is None
    assert call.estimated_cost_usd is None


def test_error_de_la_api_es_error_visible_y_queda_registrado(
    settings: Settings, db_session: Session, anthropic_mock: AnthropicMock
) -> None:
    anthropic_mock.respond(
        {
            "type": "error",
            "error": {"type": "authentication_error", "message": "invalid x-api-key"},
        },
        status=401,
    )

    with pytest.raises(ModelUnavailableError):
        _router(settings, db_session, anthropic_mock).structured(
            Purpose.SCENARIOS,
            system="s",
            user="u",
            schema=Eco,
            related_type="scenario_set",
            related_id=1,
        )

    assert _calls(db_session)[0].outcome == ModelCallOutcome.ERROR


def test_salida_que_no_cumple_el_esquema_es_error_visible(
    settings: Settings,
    db_session: Session,
    anthropic_mock: AnthropicMock,
    load_fixture: Callable[[str], Any],
) -> None:
    anthropic_mock.respond(
        _message(load_fixture, content=[{"type": "text", "text": '{"texto": "hola"}'}])
    )

    with pytest.raises(ModelUnavailableError):
        _router(settings, db_session, anthropic_mock).structured(
            Purpose.SIGNALS,
            system="s",
            user="u",
            schema=Eco,
            related_type="collection_run",
            related_id=1,
        )

    assert _calls(db_session)[0].outcome == ModelCallOutcome.ERROR


def test_modelo_sin_precio_registra_coste_desconocido(
    monkeypatch: pytest.MonkeyPatch,
    database_url: str,
    db_session: Session,
    anthropic_mock: AnthropicMock,
    load_fixture: Callable[[str], Any],
) -> None:
    monkeypatch.setenv("ATALAYA_LLM_MODEL_SIGNALS", "claude-modelo-sin-precio")
    settings = Settings(database_url=database_url)
    anthropic_mock.respond(_message(load_fixture))

    _router(settings, db_session, anthropic_mock).structured(
        Purpose.SIGNALS,
        system="s",
        user="u",
        schema=Eco,
        related_type="collection_run",
        related_id=1,
    )

    [call] = _calls(db_session)
    assert call.estimated_cost_usd is None
    assert call.input_tokens == 1200


def test_sin_simulacion_ninguna_llamada_sale_a_internet(
    settings: Settings, db_session: Session
) -> None:
    """Salvaguarda: un cliente sin simular apunta al puerto local cerrado, no a la API real."""
    import anthropic

    client = anthropic.Anthropic(api_key="clave-de-test", max_retries=0)
    router = ModelRouter(
        settings=settings,
        provider=AnthropicProvider(client),
        session=db_session,
        prices=PriceTable.from_file(),
    )

    with pytest.raises(ModelUnavailableError, match="APIConnectionError"):
        router.structured(
            Purpose.SIGNALS,
            system="s",
            user="u",
            schema=Eco,
            related_type="collection_run",
            related_id=1,
        )
