"""Arranque de la aplicación (T016, FR-037).

Fuera del contenedor solo se escucha en loopback. Dentro del contenedor se escucha en todas las
interfaces del contenedor, porque el Compose publica el puerto únicamente en 127.0.0.1 del equipo.
"""

from __future__ import annotations

import uvicorn

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
CONTAINER_PORT = 8000


class LauncherError(ValueError):
    pass


def resolve_bind(
    *, host: str | None, port: int | None, in_container: bool, default_port: int
) -> tuple[str, int]:
    if in_container:
        return host or "0.0.0.0", port or CONTAINER_PORT  # noqa: S104 (solo dentro del contenedor)
    chosen = host or "127.0.0.1"
    if chosen not in LOOPBACK_HOSTS:
        raise LauncherError(
            "Sin login, Atalaya solo puede escuchar en 127.0.0.1, localhost o ::1 "
            f"(pedido: {chosen})."
        )
    return chosen, port or default_port


def serve(host: str, port: int) -> None:
    # Un solo proceso: el planificador de recogidas no debe duplicarse (research.md §5).
    uvicorn.run("atalaya.main:create_app", factory=True, host=host, port=port, workers=1)
