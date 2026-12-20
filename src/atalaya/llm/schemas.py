"""Esquemas de las salidas estructuradas del modelo (contracts/llm-outputs.md).

Base común: los esquemas de cada propósito se añaden con su historia de usuario.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class StructuredOutput(BaseModel):
    """Base de toda salida del modelo: sin campos extra, para que el esquema sea estricto."""

    model_config = ConfigDict(extra="forbid")
