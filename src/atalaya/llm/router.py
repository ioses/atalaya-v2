"""Routing de modelos por propósito y registro de cada llamada (T027, FR-037a, FR-038).

Cada llamada deja una fila en `model_calls` (con `flush`; la confirma quien llama, también en
caso de error). Cualquier fallo se convierte en `ModelUnavailableError`: no se cambia de modelo
ni se guarda nada a medias.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from atalaya.config import Effort, Purpose, Settings
from atalaya.db.models import ModelCall, ModelCallOutcome
from atalaya.llm.anthropic_provider import ProviderError, ProviderResponse
from atalaya.llm.usage import PriceTable


class Provider(Protocol):
    name: str

    def complete(
        self,
        *,
        model: str,
        effort: Effort,
        max_tokens: int,
        system: str,
        user: str,
        schema: type[BaseModel],
    ) -> ProviderResponse: ...


class ModelUnavailableError(Exception):
    """El modelo no pudo dar una respuesta válida; el analista debe ver el error."""


@dataclass(frozen=True)
class StructuredResult[T: BaseModel]:
    parsed: T
    model_call_id: int


STOP_OUTCOMES = {
    "refusal": (ModelCallOutcome.REFUSAL, "El modelo rechazó la petición"),
    "max_tokens": (ModelCallOutcome.MAX_TOKENS, "La respuesta se cortó por el límite de tokens"),
}


class ModelRouter:
    def __init__(
        self, *, settings: Settings, provider: Provider, session: Session, prices: PriceTable
    ) -> None:
        self._settings = settings
        self._provider = provider
        self._session = session
        self._prices = prices

    def structured[T: BaseModel](
        self,
        purpose: Purpose,
        *,
        system: str,
        user: str,
        schema: type[T],
        related_type: str,
        related_id: int,
    ) -> StructuredResult[T]:
        choice = self._settings.model_for(purpose)
        call = ModelCall(
            provider=self._provider.name,
            model=choice.model,
            effort=choice.effort,
            purpose=purpose,
            related_type=related_type,
            related_id=related_id,
        )

        try:
            response = self._provider.complete(
                model=choice.model,
                effort=choice.effort,
                max_tokens=choice.max_tokens,
                system=system,
                user=user,
                schema=schema,
            )
        except ProviderError as exc:
            self._record(call, ModelCallOutcome.ERROR, error=str(exc))
            raise ModelUnavailableError(str(exc)) from exc

        call.input_tokens = response.input_tokens
        call.output_tokens = response.output_tokens
        call.estimated_cost_usd = self._prices.estimate(
            choice.model, response.input_tokens, response.output_tokens
        )

        if response.stop_reason in STOP_OUTCOMES:
            outcome, message = STOP_OUTCOMES[response.stop_reason]
            self._record(call, outcome, error=message)
            raise ModelUnavailableError(message)

        try:
            parsed = schema.model_validate_json(response.text or "")
        except ValidationError as exc:
            message = f"La respuesta no cumple el esquema: {exc.error_count()} errores"
            self._record(call, ModelCallOutcome.ERROR, error=message)
            raise ModelUnavailableError(message) from exc

        self._record(call, ModelCallOutcome.OK)
        return StructuredResult(parsed=parsed, model_call_id=call.id)

    def _record(self, call: ModelCall, outcome: ModelCallOutcome, error: str | None = None) -> None:
        call.outcome = outcome
        call.error = error
        self._session.add(call)
        self._session.flush()
