"""Segmentación en frases con identificador estable (T044, research.md §17).

Reglas propias, sin dependencias: se corta por párrafos (saltos de línea) y, dentro de cada
párrafo, en un fin de frase (. ! ? … 。, con comillas o paréntesis de cierre opcionales) seguido
de espacio y de un inicio de frase, salvo tras una abreviatura conocida. Las posiciones apuntan
al texto original sin modificarlo. Una segmentación imperfecta solo cambia el tamaño de las
citas, nunca su exactitud.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

ABBREVIATIONS: dict[str, tuple[str, ...]] = {
    "es": (
        "Sr.",
        "Sra.",
        "Srta.",
        "Dr.",
        "Dra.",
        "D.",
        "Dña.",
        "art.",
        "arts.",
        "núm.",
        "pág.",
        "págs.",
        "etc.",
        "aprox.",
        "EE.",
        "UU.",
        "p.",
        "ej.",
        "Excmo.",
        "Excma.",
        "Ud.",
        "Uds.",
        "vol.",
        "cap.",
        "n.º",
        "nº.",
        "S.A.",
        "S.L.",
    ),
    "en": (
        "Mr.",
        "Mrs.",
        "Ms.",
        "Dr.",
        "Prof.",
        "U.S.",
        "U.K.",
        "U.N.",
        "e.g.",
        "i.e.",
        "etc.",
        "No.",
        "Inc.",
        "Ltd.",
        "Co.",
        "Corp.",
        "vs.",
        "St.",
        "Jan.",
        "Feb.",
        "Mar.",
        "Apr.",
        "Jun.",
        "Jul.",
        "Aug.",
        "Sep.",
        "Sept.",
        "Oct.",
        "Nov.",
        "Dec.",
        "Gov.",
        "Sen.",
        "Rep.",
    ),
    "fr": ("M.", "Mme.", "Mlle.", "Dr.", "etc.", "p.", "art.", "n°.", "av."),
}

# Fin de frase: signos de cierre y comillas/paréntesis de cierre opcionales (con el espacio
# fino del francés antes de «»).
_END = re.compile(r"[.!?…。]+(?:\s?[\"'»”’)\]])*")
# Inicio de la frase siguiente: mayúscula, cifra o signo de apertura.
_NEXT_START = re.compile(r"\s+(?=[«\"“¿¡(\[]?[A-ZÁÉÍÓÚÜÑÀÈÌÒÙÂÊÎÔÛÇ0-9])")
_PARAGRAPH = re.compile(r"[^\n]+")
_LAST_WORD = re.compile(r"(\S+)$")


@dataclass(frozen=True)
class Span:
    index: int
    start: int
    end: int


# Una abreviatura nunca es más larga que esto: la búsqueda hacia atrás es acotada (tiempo lineal).
_LOOKBACK = 64


def _is_abbreviation(text: str, end: int, language: str) -> bool:
    match = _LAST_WORD.search(text, max(0, end - _LOOKBACK), end)
    if match is None:
        return False
    word = match.group(1).lstrip('«"“(¿¡[')
    if re.fullmatch(r"[A-ZÁÉÍÓÚÑ]\.", word):  # inicial: "J. Smith"
        return True
    known = ABBREVIATIONS.get(language, ()) + ABBREVIATIONS["en"]
    return any(word == abbr or word.endswith(abbr) and "." in abbr[:-1] for abbr in known)


def _trimmed(text: str, start: int, end: int) -> tuple[int, int] | None:
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return (start, end) if start < end else None


def segment(text: str, language: str) -> list[Span]:
    pieces: list[tuple[int, int]] = []
    for paragraph in _PARAGRAPH.finditer(text):
        p_start, p_end = paragraph.span()
        sentence_start = p_start
        for end_match in _END.finditer(text, p_start, p_end):
            end = end_match.end()
            following = _NEXT_START.match(text, end, p_end)
            if following is None or _is_abbreviation(text, end_match.start() + 1, language):
                continue
            if (piece := _trimmed(text, sentence_start, end)) is not None:
                pieces.append(piece)
            sentence_start = following.end()
        if (piece := _trimmed(text, sentence_start, p_end)) is not None:
            pieces.append(piece)
    return [Span(i, s, e) for i, (s, e) in enumerate(pieces, start=1)]
