"""Conector de APIs públicas JSON (T047, contracts/connectors.md).

`api_mapping` indica la ruta de la lista (`list_path`) y los campos de título, contenido, URL,
fecha de publicación e idioma. Si incluye `full_text_url`, se descarga ese documento y su texto
completo sustituye al campo de contenido (p. ej. `raw_text_url` del Federal Register).
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

from atalaya.ingest.connectors.base import (
    ConnectorError,
    FetchResult,
    HttpConnector,
    RawItem,
    older,
)
from atalaya.ingest.text import document_to_text, fragment_to_text


def _path(data: Any, dotted: str) -> Any:
    for key in dotted.split("."):
        if not isinstance(data, dict) or key not in data:
            return None
        data = data[key]
    return data


def _parse_date(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        try:
            parsed = datetime.combine(date.fromisoformat(value.strip()), datetime.min.time())
        except ValueError:
            return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


class JsonApiConnector(HttpConnector):
    def fetch(self, source: Any, since: datetime | None) -> FetchResult:
        mapping: dict[str, str] = source.api_mapping or {}
        result = FetchResult()
        if not self._robots.allowed(source.channel_url):
            result.blocked_by_robots += 1
            return result
        response = self._get_channel(source.channel_url)
        try:
            data = response.json()
        except ValueError as exc:
            raise ConnectorError("La API no devolvió JSON") from exc
        items = _path(data, mapping["list_path"])
        if not isinstance(items, list):
            raise ConnectorError(f"La respuesta no tiene la lista «{mapping['list_path']}»")

        for raw in items:
            url = str(_path(raw, mapping["url"]) or "").strip()
            if not url:
                continue
            published = (
                _parse_date(_path(raw, mapping["published"])) if "published" in mapping else None
            )
            result.oldest_available_at = older(result.oldest_available_at, published)
            if since is not None and published is not None and published < since:
                continue
            content = self._full_text(raw, mapping, result)
            if content is None:
                content = fragment_to_text(str(_path(raw, mapping["content"]) or ""))
            if not content:
                continue
            language = str(_path(raw, mapping["language"]) or "") if "language" in mapping else ""
            result.items.append(
                RawItem(
                    url=url,
                    title=fragment_to_text(str(_path(raw, mapping["title"]) or "")),
                    content=content,
                    language=language.lower()[:2] or source.language,
                    published_at=published,
                )
            )
        return result

    def _full_text(self, raw: Any, mapping: dict[str, str], result: FetchResult) -> str | None:
        field = mapping.get("full_text_url")
        url = str(_path(raw, field) or "").strip() if field else ""
        if not url:
            return None
        response = self._get_optional(url, result)
        if response is None:
            return None
        return document_to_text(response.text, response.headers.get("content-type", ""))
