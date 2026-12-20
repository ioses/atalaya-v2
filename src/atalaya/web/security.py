"""Protección local: Host, CSRF y Origin (contracts/http-routes.md, "Reglas comunes").

Aunque la app solo escucha en 127.0.0.1, una página maliciosa abierta en el mismo navegador
podría enviarle peticiones. Por eso:
- solo se aceptan peticiones con cabecera Host 127.0.0.1 o localhost (contra DNS rebinding);
- toda petición que cambia datos exige un token CSRF (cookie + cabecera o campo de formulario);
- si llega cabecera Origin, debe ser local.
"""

from __future__ import annotations

import secrets
from collections.abc import Awaitable, Callable
from urllib.parse import urlsplit

from fastapi import HTTPException, Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

ALLOWED_HOSTS = ["127.0.0.1", "localhost"]
CSRF_COOKIE = "atalaya_csrf"
CSRF_HEADER = "X-CSRF-Token"
CSRF_FIELD = "csrf_token"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def _is_local_origin(origin: str) -> bool:
    parts = urlsplit(origin)
    return parts.scheme == "http" and parts.hostname in ALLOWED_HOSTS


class CsrfCookieMiddleware(BaseHTTPMiddleware):
    """Garantiza que cada navegador tenga su token CSRF y lo deja en `request.state`."""

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        existing = request.cookies.get(CSRF_COOKIE)
        token = existing or secrets.token_urlsafe(32)
        request.state.csrf_token = token
        response = await call_next(request)
        if existing is None:
            response.set_cookie(CSRF_COOKIE, token, httponly=True, samesite="strict")
        return response


async def csrf_protect(request: Request) -> None:
    """Dependencia global: rechaza escrituras sin token válido o con Origin ajeno."""
    if request.method in SAFE_METHODS:
        return
    origin = request.headers.get("origin")
    if origin is not None and not _is_local_origin(origin):
        raise HTTPException(status_code=403, detail="Origen no permitido")

    sent: str | None = request.headers.get(CSRF_HEADER)
    if sent is None and request.headers.get("content-type", "").startswith(
        ("application/x-www-form-urlencoded", "multipart/form-data")
    ):
        value = (await request.form()).get(CSRF_FIELD)
        sent = value if isinstance(value, str) else None

    expected = request.cookies.get(CSRF_COOKIE)
    if not expected or not sent or not secrets.compare_digest(expected, sent):
        raise HTTPException(status_code=403, detail="Token CSRF ausente o no válido")
