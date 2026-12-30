"""Plantillas Jinja2 con traducciones gettext por idioma (T022, principio IX).

Los catálogos `.po` se compilan en memoria al arrancar: no hay archivos `.mo` que mantener.
"""

from __future__ import annotations

from datetime import UTC, datetime
from functools import cache
from io import BytesIO
from pathlib import Path
from typing import Any

from babel.messages.mofile import write_mo
from babel.messages.pofile import read_po
from babel.support import Translations
from fastapi import Request
from fastapi.responses import HTMLResponse
from jinja2 import Environment, FileSystemLoader, select_autoescape

WEB_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = WEB_DIR / "templates"
STATIC_DIR = WEB_DIR / "static"
I18N_DIR = WEB_DIR / "i18n"

LANGUAGES = ("es", "en")
DEFAULT_LANGUAGE = "es"
LANG_COOKIE = "lang"


@cache
def translations(lang: str) -> Translations:
    po_path = I18N_DIR / lang / "LC_MESSAGES" / "messages.po"
    with po_path.open("rb") as fh:
        catalog = read_po(fh, locale=lang)
    buffer = BytesIO()
    write_mo(buffer, catalog)
    buffer.seek(0)
    return Translations(buffer)


@cache
def environment(lang: str) -> Environment:
    env = Environment(
        loader=FileSystemLoader(TEMPLATES_DIR),
        autoescape=select_autoescape(["html"]),
        extensions=["jinja2.ext.i18n"],
    )
    env.install_gettext_translations(translations(lang), newstyle=True)  # type: ignore[attr-defined]
    env.filters["utc"] = utc
    env.filters["day"] = day
    return env


def utc(value: datetime) -> str:
    """Fecha y hora en UTC, como se muestra la fecha de corte (FR-027)."""
    return value.astimezone(UTC).strftime("%Y-%m-%d %H:%M")


def day(value: datetime | None) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%d") if value else ""


def request_language(request: Request) -> str:
    lang = request.cookies.get(LANG_COOKIE)
    return lang if lang in LANGUAGES else DEFAULT_LANGUAGE


def gettext_for(request: Request) -> Any:
    return translations(request_language(request)).gettext


def render(
    request: Request, template: str, context: dict[str, Any] | None = None, status_code: int = 200
) -> HTMLResponse:
    lang = request_language(request)
    full_context = {
        "request": request,
        "lang": lang,
        "languages": LANGUAGES,
        "csrf_token": getattr(request.state, "csrf_token", ""),
        **(context or {}),
    }
    html = environment(lang).get_template(template).render(full_context)
    return HTMLResponse(html, status_code=status_code)
