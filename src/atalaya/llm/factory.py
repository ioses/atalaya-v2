"""Construcción del router de modelos (research.md §10).

El cliente de Anthropic se crea una vez por proceso con la clave de la configuración; los tests
lo sustituyen por uno que simula la API en su frontera HTTP.
"""

from __future__ import annotations

import anthropic
from sqlalchemy.orm import Session

from atalaya.config import Settings
from atalaya.llm.anthropic_provider import AnthropicProvider
from atalaya.llm.router import ModelRouter, ModelUnavailableError
from atalaya.llm.usage import PriceTable


def build_client(settings: Settings) -> anthropic.Anthropic:
    key = settings.anthropic_api_key.get_secret_value() if settings.anthropic_api_key else None
    try:
        return anthropic.Anthropic(api_key=key)
    except anthropic.AnthropicError as exc:
        raise ModelUnavailableError(f"No se pudo crear el cliente de Anthropic: {exc}") from exc


def build_router(
    session: Session, settings: Settings, client: anthropic.Anthropic | None = None
) -> ModelRouter:
    return ModelRouter(
        settings=settings,
        provider=AnthropicProvider(client or build_client(settings)),
        session=session,
        prices=PriceTable.from_file(settings.config_dir / "model_prices.toml")
        if (settings.config_dir / "model_prices.toml").is_file()
        else PriceTable.from_file(),
    )
