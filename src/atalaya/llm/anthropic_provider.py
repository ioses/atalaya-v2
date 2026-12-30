"""Proveedor Claude API (T027, research.md §10).

- Salida estructurada con `output_config.format` y el esquema derivado del modelo Pydantic.
- Sin herramientas: el modelo solo devuelve datos, nunca ejecuta acciones (FR-011).
- Sin `temperature` ni fallback de modelo (FR-037a).
- Se comprueba `stop_reason` antes de validar la salida.
- Siempre en streaming; el límite de salida llega por propósito desde la configuración.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import anthropic
from anthropic.lib._parse._transform import transformed_json_schema
from anthropic.types import MessageParam, OutputConfigParam
from pydantic import TypeAdapter

from atalaya.config import Effort


class ProviderError(Exception):
    """El proveedor no pudo atender la petición (red, autenticación, límites, API)."""


@dataclass(frozen=True)
class ProviderResponse:
    text: str | None
    stop_reason: str | None
    input_tokens: int
    output_tokens: int


def json_schema_for(schema: type[Any]) -> dict[str, Any]:
    """Esquema JSON tal como lo genera el SDK en `messages.parse` (función interna del SDK,
    versión fijada en uv.lock; si cambia, lo detecta test_model_router)."""
    return transformed_json_schema(TypeAdapter(schema))


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, client: anthropic.Anthropic) -> None:
        self._client = client

    def complete(
        self,
        *,
        model: str,
        effort: Effort,
        max_tokens: int,
        system: str,
        user: str,
        schema: type[Any],
    ) -> ProviderResponse:
        messages: list[MessageParam] = [{"role": "user", "content": user}]
        output_config: OutputConfigParam = {
            "effort": effort,
            "format": {"type": "json_schema", "schema": json_schema_for(schema)},
        }
        try:
            # Streaming siempre: el SDK lo exige para salidas largas (el informe, 32 000 tokens) y
            # evita cortes de red en respuestas que tardan minutos.
            with self._client.messages.stream(
                model=model,
                max_tokens=max_tokens,
                system=system,
                messages=messages,
                output_config=output_config,
            ) as stream:
                message = stream.get_final_message()
        except anthropic.APIError as exc:
            raise ProviderError(f"{type(exc).__name__}: {exc}") from exc

        text = next((block.text for block in message.content if block.type == "text"), None)
        return ProviderResponse(
            text=text,
            stop_reason=message.stop_reason,
            input_tokens=message.usage.input_tokens,
            output_tokens=message.usage.output_tokens,
        )
