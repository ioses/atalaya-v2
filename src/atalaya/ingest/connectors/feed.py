"""Conector RSS/Atom (T047, contracts/connectors.md)."""

from __future__ import annotations

import calendar
from datetime import UTC, datetime
from typing import Any

import feedparser

from atalaya.ingest.connectors.base import (
    ConnectorError,
    FetchResult,
    HttpConnector,
    RawItem,
    older,
)
from atalaya.ingest.text import fragment_to_text, page_to_text


def _published(entry: Any) -> datetime | None:
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if not parsed:
        return None
    return datetime.fromtimestamp(calendar.timegm(parsed), tz=UTC)


def _language(entry: Any, feed: Any, default: str) -> str:
    raw = entry.get("language") or entry.get("dc_language") or feed.get("language") or ""
    code = str(raw).strip().lower()[:2]
    return code if code.isalpha() and len(code) == 2 else default


def _full_content(entry: Any) -> str | None:
    """Contenido completo si el feed lo trae (content:encoded o content de Atom)."""
    for block in entry.get("content") or []:
        text = fragment_to_text(str(block.get("value", "")))
        if text:
            return text
    return None


class FeedConnector(HttpConnector):
    def fetch(self, source: Any, since: datetime | None) -> FetchResult:
        result = FetchResult()
        if not self._robots.allowed(source.channel_url):
            result.blocked_by_robots += 1
            return result
        response = self._get_channel(source.channel_url)
        parsed = feedparser.parse(response.content)
        if parsed.get("bozo") and not parsed.entries:
            raise ConnectorError("El canal no es un feed RSS/Atom legible")
        if not parsed.entries and not parsed.feed.get("title"):
            raise ConnectorError("El canal no es un feed RSS/Atom legible")

        for entry in parsed.entries:
            url = str(entry.get("link") or "").strip()
            if not url:
                continue
            published = _published(entry)
            result.oldest_available_at = older(result.oldest_available_at, published)
            if since is not None and published is not None and published < since:
                continue
            content = _full_content(entry)
            if content is None:
                page = self._get_optional(url, result)
                content = page_to_text(page.text) if page is not None else None
            if content is None:
                content = fragment_to_text(str(entry.get("summary") or ""))
            if not content:
                continue  # sin contenido no hay evidencia
            result.items.append(
                RawItem(
                    url=url,
                    title=fragment_to_text(str(entry.get("title") or "")),
                    content=content,
                    language=_language(entry, parsed.feed, source.language),
                    published_at=published,
                )
            )
        return result
