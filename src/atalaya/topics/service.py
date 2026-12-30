"""Alta y edición de temas y fuentes (T034; spec.md Historia 1; data-model.md §1).

Las reglas de aplicación de data-model.md se comprueban aquí y devuelven los errores por campo
para mostrarlos en el formulario. La base de datos repite las que puede (CHECK, UNIQUE).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from urllib.parse import urlsplit

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atalaya.db.models import (
    Channel,
    Document,
    DocumentTopic,
    LicenseStatus,
    Reliability,
    Source,
    Topic,
    TopicKeyword,
)
from atalaya.i18n import N_, Message

MIN_SOURCES = 3
MAX_SOURCES = 6
BASE_LANGUAGES = ("es", "en")
DEFAULT_INITIAL_WINDOW_DAYS = 30
LANGUAGE_CODE = re.compile(r"^[a-z]{2}$")
API_MAPPING_REQUIRED = ("list_path", "title", "content", "url")
# full_text_url: campo con la URL del texto completo, que se descarga en lugar del contenido.
API_MAPPING_OPTIONAL = ("published", "language", "full_text_url")


class InvalidInput(Exception):
    def __init__(self, errors: dict[str, Message]) -> None:
        super().__init__(", ".join(errors))
        self.errors = errors


# --- Fuentes ------------------------------------------------------------------------------


@dataclass
class SourceInput:
    name: str = ""
    homepage_url: str = ""
    channel: str = ""
    channel_url: str = ""
    api_mapping: str = ""
    language: str = ""
    license_status: str = ""
    license: str = ""
    reliability: str = ""
    tos_confirmed: bool = False


def _is_http_url(value: str) -> bool:
    parts = urlsplit(value)
    return parts.scheme in ("http", "https") and bool(parts.netloc)


def _parse_api_mapping(raw: str, errors: dict[str, Message]) -> dict[str, str] | None:
    if not raw.strip():
        errors["api_mapping"] = Message(N_("El canal API necesita su mapeo de campos."))
        return None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        errors["api_mapping"] = Message(N_("El mapeo de campos no es un JSON válido."))
        return None
    if not isinstance(data, dict) or not all(isinstance(v, str) for v in data.values()):
        errors["api_mapping"] = Message(
            N_("El mapeo de campos debe ser un objeto JSON con textos.")
        )
        return None
    missing = [key for key in API_MAPPING_REQUIRED if not data.get(key)]
    unknown = [key for key in data if key not in API_MAPPING_REQUIRED + API_MAPPING_OPTIONAL]
    if missing or unknown:
        errors["api_mapping"] = Message(
            N_("Al mapeo le faltan campos (%(missing)s) o sobran (%(unknown)s)."),
            {"missing": ", ".join(missing) or "—", "unknown": ", ".join(unknown) or "—"},
        )
        return None
    return {str(k): str(v) for k, v in data.items()}


def _validate_source(data: SourceInput) -> tuple[dict[str, object], dict[str, Message]]:
    errors: dict[str, Message] = {}
    values: dict[str, object] = {}

    name = data.name.strip()
    if not name:
        errors["name"] = Message(N_("El nombre es obligatorio."))
    values["name"] = name

    for field_name in ("homepage_url", "channel_url"):
        url = getattr(data, field_name).strip()
        if not _is_http_url(url):
            errors[field_name] = Message(N_("Escribe una URL http o https completa."))
        values[field_name] = url

    try:
        channel = Channel(data.channel)
    except ValueError:
        errors["channel"] = Message(N_("Elige el canal: RSS o API."))
        channel = None
    values["channel"] = channel
    values["api_mapping"] = (
        _parse_api_mapping(data.api_mapping, errors) if channel == Channel.API else None
    )

    language = data.language.strip().lower()
    if not language:
        errors["language"] = Message(N_("Indica el idioma de la fuente."))
    elif not LANGUAGE_CODE.match(language):
        errors["language"] = Message(
            N_("El idioma debe ser un código de dos letras (por ejemplo es, en, fr).")
        )
    values["language"] = language

    try:
        license_status = LicenseStatus(data.license_status)
    except ValueError:
        errors["license_status"] = Message(N_("Indica si la licencia es conocida o desconocida."))
        license_status = None
    license_text = data.license.strip()
    if license_status == LicenseStatus.KNOWN and not license_text:
        errors["license"] = Message(N_("Escribe la licencia o márcala como desconocida."))
    values["license_status"] = license_status
    values["license"] = license_text if license_status == LicenseStatus.KNOWN else None

    try:
        values["reliability"] = Reliability(data.reliability)
    except ValueError:
        errors["reliability"] = Message(N_("Indica la fiabilidad de la fuente (A–F)."))

    return values, errors


def create_source(session: Session, data: SourceInput, now: datetime) -> Source:
    values, errors = _validate_source(data)
    if errors:
        raise InvalidInput(errors)
    source = Source(**values, tos_confirmed_at=now if data.tos_confirmed else None)
    session.add(source)
    session.flush()
    return source


def update_source(session: Session, source: Source, data: SourceInput, now: datetime) -> Source:
    values, errors = _validate_source(data)
    if errors:
        raise InvalidInput(errors)
    for key, value in values.items():
        setattr(source, key, value)
    if not data.tos_confirmed:
        source.tos_confirmed_at = None
    elif source.tos_confirmed_at is None:
        source.tos_confirmed_at = now
    source.updated_at = now  # la siguiente recogida revisa con ella todo el periodo inicial
    session.flush()
    return source


# --- Temas --------------------------------------------------------------------------------


@dataclass
class TopicInput:
    name: str = ""
    description: str = ""
    regions: str = ""
    horizon_year: str = ""
    initial_window_days: str = ""
    keywords_es: str = ""
    keywords_en: str = ""
    keywords_other: str = ""
    source_ids: list[int] = field(default_factory=list)


def _split_terms(raw: str) -> list[str]:
    seen: dict[str, str] = {}
    for part in re.split(r"[,\n]", raw):
        term = part.strip()
        if term and term.casefold() not in seen:
            seen[term.casefold()] = term
    return list(seen.values())


def _parse_other_keywords(raw: str, errors: dict[str, Message]) -> list[tuple[str, str]]:
    keywords: list[tuple[str, str]] = []
    for number, line in enumerate(raw.splitlines(), start=1):
        if not line.strip():
            continue
        language, sep, terms = line.partition(":")
        language = language.strip().lower()
        if not sep or not LANGUAGE_CODE.match(language) or not _split_terms(terms):
            errors["keywords_other"] = Message(
                N_(
                    "Línea %(line)s: usa el formato «idioma: término, término» (p. ej. «fr: embargo»)."  # noqa: E501 (msgid de una pieza)
                ),
                {"line": number},
            )
            continue
        keywords += [(language, term) for term in _split_terms(terms)]
    return keywords


def _validate_topic(
    session: Session, data: TopicInput, current_year: int, existing: Topic | None
) -> tuple[dict[str, object], list[tuple[str, str]], list[Source], dict[str, Message]]:
    errors: dict[str, Message] = {}
    values: dict[str, object] = {}

    name = data.name.strip()
    if not name:
        errors["name"] = Message(N_("El nombre es obligatorio."))
    else:
        clash = session.scalars(select(Topic.id).where(Topic.name == name)).first()
        if clash is not None and (existing is None or clash != existing.id):
            errors["name"] = Message(N_("Ya existe un tema con ese nombre."))
    values["name"] = name

    description = data.description.strip()
    if not description:
        errors["description"] = Message(N_("La descripción es obligatoria."))
    values["description"] = description
    values["regions"] = _split_terms(data.regions)

    try:
        horizon = int(data.horizon_year)
        if horizon < current_year:
            errors["horizon_year"] = Message(
                N_("El horizonte no puede ser anterior a %(year)s."), {"year": current_year}
            )
        values["horizon_year"] = horizon
    except ValueError:
        errors["horizon_year"] = Message(N_("Indica el año del horizonte (por ejemplo 2030)."))

    raw_window = data.initial_window_days.strip()
    try:
        window = int(raw_window) if raw_window else DEFAULT_INITIAL_WINDOW_DAYS
        if not 1 <= window <= 365:
            raise ValueError
        values["initial_window_days"] = window
    except ValueError:
        errors["initial_window_days"] = Message(
            N_("El periodo inicial debe estar entre 1 y 365 días.")
        )

    sources = (
        list(session.scalars(select(Source).where(Source.id.in_(data.source_ids))).all())
        if data.source_ids
        else []
    )
    if not MIN_SOURCES <= len(sources) <= MAX_SOURCES:
        errors["source_ids"] = Message(
            N_("Un tema necesita entre 3 y 6 fuentes (has elegido %(count)s)."),
            {"count": len(sources)},
        )

    keywords = [("es", t) for t in _split_terms(data.keywords_es)]
    keywords += [("en", t) for t in _split_terms(data.keywords_en)]
    if not any(lang == "es" for lang, _ in keywords):
        errors["keywords_es"] = Message(N_("Escribe al menos una palabra clave en español."))
    if not any(lang == "en" for lang, _ in keywords):
        errors["keywords_en"] = Message(N_("Escribe al menos una palabra clave en inglés."))

    other = _parse_other_keywords(data.keywords_other, errors)
    allowed = sorted(set(BASE_LANGUAGES) | {s.language for s in sources})
    rejected = sorted({lang for lang, _ in other if lang not in allowed})
    if rejected:
        errors["keywords_other"] = Message(
            N_("No hay ninguna fuente del tema en: %(rejected)s. Idiomas admitidos: %(allowed)s."),
            {"rejected": ", ".join(rejected), "allowed": ", ".join(allowed)},
        )
    keywords += other

    unique: dict[tuple[str, str], tuple[str, str]] = {}
    for lang, term in keywords:
        unique.setdefault((lang, term.casefold()), (lang, term))
    return values, list(unique.values()), sources, errors


def create_topic(session: Session, data: TopicInput, current_year: int) -> Topic:
    values, keywords, sources, errors = _validate_topic(session, data, current_year, None)
    if errors:
        raise InvalidInput(errors)
    topic = Topic(**values)
    topic.keywords = [TopicKeyword(language=lang, term=term) for lang, term in keywords]
    topic.sources = sources
    session.add(topic)
    session.flush()
    return topic


def update_topic(session: Session, topic: Topic, data: TopicInput, current_year: int) -> Topic:
    values, keywords, sources, errors = _validate_topic(session, data, current_year, topic)
    if errors:
        raise InvalidInput(errors)
    for key, value in values.items():
        setattr(topic, key, value)
    # Siempre, aunque solo cambien palabras clave o fuentes: la recogida lo usa para revisar
    # de nuevo el periodo inicial (ingest/collector.py).
    topic.updated_at = datetime.now(UTC)
    topic.keywords.clear()
    session.flush()
    topic.keywords.extend(TopicKeyword(language=lang, term=term) for lang, term in keywords)
    topic.sources = sources
    session.flush()
    return topic


DOMINANCE_PERCENT = 60  # FR-034


def dominant_source(session: Session, topic: Topic) -> tuple[str, int] | None:
    """Fuente que aporta más del 60 % de los documentos del tema (FR-034, SC-006)."""
    rows = session.execute(
        select(Source.name, func.count())
        .select_from(DocumentTopic)
        .join(Document, Document.id == DocumentTopic.document_id)
        .join(Source, Source.id == Document.source_id)
        .where(DocumentTopic.topic_id == topic.id)
        .group_by(Source.name)
        .order_by(func.count().desc(), Source.name)
    ).all()
    total = sum(count for _, count in rows)
    if not rows or rows[0][1] * 100 <= DOMINANCE_PERCENT * total:
        return None
    return rows[0][0], round(rows[0][1] * 100 / total)
