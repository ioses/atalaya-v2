"""Interfaz común de los conectores de fuentes (T047, contracts/connectors.md)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol

import httpx

from atalaya.ingest.robots import RobotsPolicy

USER_AGENT = "AtalayaBot/0.1 (+uso local de investigacion)"
HTTP_TIMEOUT_SECONDS = 20.0


class ConnectorError(Exception):
    """El canal de la fuente no se pudo leer (red, HTTP ≥ 400, formato ilegible)."""


@dataclass(frozen=True)
class RawItem:
    url: str
    title: str
    content: str
    language: str
    published_at: datetime | None


@dataclass
class FetchResult:
    items: list[RawItem] = field(default_factory=list)
    oldest_available_at: datetime | None = None
    blocked_by_robots: int = 0


class SourceLike(Protocol):
    channel_url: str
    language: str
    api_mapping: dict[str, str] | None


class Connector(Protocol):
    def fetch(self, source: Any, since: datetime | None) -> FetchResult: ...


def build_http_client() -> httpx.Client:
    return httpx.Client(
        headers={"User-Agent": USER_AGENT},
        timeout=HTTP_TIMEOUT_SECONDS,
        follow_redirects=True,
    )


class HttpConnector:
    """Base con descarga respetando robots.txt."""

    def __init__(self, client: httpx.Client, robots: RobotsPolicy) -> None:
        self._client = client
        self._robots = robots

    def _get_channel(self, url: str) -> httpx.Response:
        try:
            response = self._client.get(url)
        except httpx.HTTPError as exc:
            raise ConnectorError(f"No se pudo descargar el canal: {exc}") from exc
        if response.status_code >= 400:
            raise ConnectorError(f"El canal respondió HTTP {response.status_code}")
        return response

    def _get_optional(self, url: str, result: FetchResult) -> httpx.Response | None:
        """Descarga una página secundaria; None si robots.txt lo prohíbe o falla."""
        if not self._robots.allowed(url):
            result.blocked_by_robots += 1
            return None
        try:
            response = self._client.get(url)
        except httpx.HTTPError:
            return None
        return response if response.is_success else None


def older(a: datetime | None, b: datetime | None) -> datetime | None:
    if a is None:
        return b
    if b is None:
        return a
    return min(a, b)
