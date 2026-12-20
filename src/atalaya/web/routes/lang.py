"""`POST /lang`: cambia el idioma de la interfaz (T022)."""

from __future__ import annotations

from typing import Annotated
from urllib.parse import urlsplit

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import RedirectResponse

from atalaya.web.templating import LANG_COOKIE, LANGUAGES

router = APIRouter()

ONE_YEAR = 365 * 24 * 3600


def _local_path(referer: str | None) -> str:
    """Solo se redirige a una ruta de la propia app, nunca a otro sitio."""
    if not referer:
        return "/"
    parts = urlsplit(referer)
    path = parts.path if parts.path.startswith("/") and not parts.path.startswith("//") else "/"
    return path + (f"?{parts.query}" if parts.query else "")


@router.post("/lang")
def change_language(request: Request, lang: Annotated[str, Form()]) -> RedirectResponse:
    if lang not in LANGUAGES:
        raise HTTPException(status_code=422, detail="Idioma no admitido")
    response = RedirectResponse(_local_path(request.headers.get("referer")), status_code=303)
    response.set_cookie(LANG_COOKIE, lang, max_age=ONE_YEAR, samesite="strict")
    return response
