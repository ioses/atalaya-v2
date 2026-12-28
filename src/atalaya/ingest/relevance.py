"""Relevancia por palabras clave (T045, research.md §6, FR-007).

Un documento es relevante si contiene alguna palabra clave del tema en español, en inglés o en
el idioma del propio documento, como palabra completa, sin distinguir mayúsculas (NFC +
casefold). Las siglas con puntos admiten espacios tras cada punto: «EE.UU.» coincide también
con «EE. UU.».
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cache

BASE_LANGUAGES = ("es", "en")


@dataclass(frozen=True)
class Keyword:
    term: str
    language: str


def normalize(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


@cache
def _pattern(term: str) -> re.Pattern[str]:
    parts = []
    for char in normalize(term).strip():
        if char.isspace():
            parts.append(r"\s+")
        elif char == ".":
            parts.append(r"\.\s*")
        else:
            parts.append(re.escape(char))
    body = re.sub(r"(\\s\+)+", r"\\s+", "".join(parts))
    # Si el término termina en punto, el espacio opcional no forma parte de la coincidencia.
    body = body.removesuffix(r"\s*")
    return re.compile(rf"(?<!\w){body}(?!\w)")


def matching_keywords(text: str, keywords: Sequence[Keyword], document_language: str) -> list[str]:
    languages = {*BASE_LANGUAGES, document_language}
    haystack = normalize(text)
    return [
        kw.term
        for kw in keywords
        if kw.language in languages and _pattern(kw.term).search(haystack) is not None
    ]
