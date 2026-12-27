"""Mensajes traducibles fuera de las plantillas.

`N_` marca un texto para que Babel lo extraiga sin traducirlo en ese momento; la plantilla lo
traduce después con el idioma de la petición.
"""

from __future__ import annotations

from dataclasses import dataclass, field


def N_(message: str) -> str:  # noqa: N802 (nombre estándar de gettext)
    return message


@dataclass(frozen=True)
class Message:
    """Texto traducible con parámetros `%(nombre)s`."""

    msgid: str
    params: dict[str, str | int] = field(default_factory=dict)
