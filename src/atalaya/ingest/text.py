"""Conversión de HTML a texto para guardar la evidencia (research.md §3)."""

from __future__ import annotations

import html
import re

import trafilatura

_BLOCK_TAGS = re.compile(r"(?i)<\s*(br|/p|/div|/li|/h[1-6]|/tr|/blockquote|/section)\b[^>]*>")
_TAGS = re.compile(r"<[^>]+>")
_PRE = re.compile(r"(?is)<pre[^>]*>(.*?)</pre>")
_SPACES = re.compile(r"[ \t\r\f\v]+")
# Caracteres de control salvo tabulador y salto de línea (PostgreSQL no admite NUL en texto).
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean_text(text: str) -> str:
    return _CONTROL.sub("", text)


def _tidy(text: str) -> str:
    text = clean_text(text)
    lines = (_SPACES.sub(" ", line).strip() for line in text.splitlines())
    return "\n".join(line for line in lines if line)


def fragment_to_text(fragment: str) -> str:
    """Texto de un fragmento HTML corto (descripción o contenido de un feed)."""
    with_breaks = _BLOCK_TAGS.sub("\n", fragment)
    return _tidy(html.unescape(_TAGS.sub("", with_breaks)))


def page_to_text(page: str) -> str | None:
    """Texto principal de una página web (sin menús ni pies), o None si no hay texto útil."""
    extracted = trafilatura.extract(
        clean_text(page), include_comments=False, include_tables=False, favor_precision=True
    )
    return _tidy(extracted) if extracted else None


def document_to_text(body: str, content_type: str) -> str | None:
    """Texto completo de un documento descargado: texto plano, HTML con <pre> o página HTML."""
    if content_type.startswith("text/plain") and "<pre" not in body[:2000].lower():
        return _tidy(body) or None
    pre = _PRE.search(body)
    if pre is not None:
        return _tidy(html.unescape(_TAGS.sub("", pre.group(1)))) or None
    return page_to_text(body)
