"""Catálogos completos en español y en inglés (T087, principio IX, FR-036).

Los textos se extraen del código y de las plantillas igual que `pybabel extract` (babel.cfg),
así que un texto nuevo sin traducir hace fallar el test aunque nadie regenere el `.pot`.
"""

from __future__ import annotations

import re
from pathlib import Path

from babel.messages.extract import extract_from_dir
from babel.messages.pofile import read_po

ROOT = Path(__file__).resolve().parents[2]
I18N = ROOT / "src" / "atalaya" / "web" / "i18n"
METHODS = [
    ("src/**.py", "python"),
    ("src/atalaya/web/templates/**.html", "jinja2"),
    ("src/atalaya/web/templates/**.md", "jinja2"),
]
OPTIONS = {
    "src/atalaya/web/templates/**.html": {"extensions": "jinja2.ext.i18n"},
    "src/atalaya/web/templates/**.md": {"extensions": "jinja2.ext.i18n"},
}
# Textos que se escriben igual en los dos idiomas.
IDENTICAL = {"Drivers", "Error", "Social", "Legal", "5 · Improbable"}
PLACEHOLDER = re.compile(r"%\(\w+\)s|%%")


def _source_messages() -> set[str]:
    found = set()
    for _file, _line, message, _comments, _context in extract_from_dir(
        str(ROOT), METHODS, options_map=OPTIONS
    ):
        if isinstance(message, str) and message:
            found.add(message)
    return found


def _catalog(lang: str) -> dict[str, str]:
    with (I18N / lang / "LC_MESSAGES" / "messages.po").open("rb") as fh:
        return {m.id: m.string for m in read_po(fh, locale=lang) if isinstance(m.id, str) and m.id}


def test_todos_los_textos_tienen_traduccion_en_espanol_y_en_ingles() -> None:
    messages = _source_messages()
    assert len(messages) > 300  # la extracción funciona
    es, en = _catalog("es"), _catalog("en")
    missing_es = sorted(m for m in messages if not es.get(m))
    missing_en = sorted(m for m in messages if not en.get(m))
    assert missing_es == [] and missing_en == []


def test_el_ingles_no_es_una_copia_del_espanol() -> None:
    en = _catalog("en")
    copied = sorted(m for m in _source_messages() if en.get(m) == m and m not in IDENTICAL)
    assert copied == []


def test_las_traducciones_conservan_los_parametros() -> None:
    en = _catalog("en")
    broken = [
        m
        for m in _source_messages()
        if sorted(PLACEHOLDER.findall(m)) != sorted(PLACEHOLDER.findall(en.get(m, "")))
    ]
    assert broken == []
