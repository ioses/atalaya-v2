"""Reglas de acceso robots.txt (T046, research.md §4, FR-005).

Se descarga el robots.txt de cada host una vez por recogida. Un 404 o 410 significa "sin
restricciones". Cualquier otro error (red, 401/403, 5xx) hace fallar la fuente en esa recogida:
nunca se presupone permiso.
"""

from __future__ import annotations

import urllib.robotparser
from urllib.parse import urlsplit

import httpx

ALLOW_ALL_STATUSES = frozenset({404, 410})


class RobotsUnavailable(Exception):
    """No se pudo leer el robots.txt del host."""


class RobotsPolicy:
    def __init__(self, client: httpx.Client, user_agent: str) -> None:
        self._client = client
        self._user_agent = user_agent
        self._parsers: dict[str, urllib.robotparser.RobotFileParser] = {}

    def _parser(self, url: str) -> urllib.robotparser.RobotFileParser:
        parts = urlsplit(url)
        host = f"{parts.scheme}://{parts.netloc}"
        if host not in self._parsers:
            try:
                response = self._client.get(f"{host}/robots.txt")
            except httpx.HTTPError as exc:
                raise RobotsUnavailable(f"No se pudo leer {host}/robots.txt: {exc}") from exc
            parser = urllib.robotparser.RobotFileParser()
            if response.status_code in ALLOW_ALL_STATUSES:
                parser.parse([])
            elif response.is_success:
                parser.parse(response.text.splitlines())
            else:
                raise RobotsUnavailable(f"{host}/robots.txt respondió HTTP {response.status_code}")
            self._parsers[host] = parser
        return self._parsers[host]

    def allowed(self, url: str) -> bool:
        return self._parser(url).can_fetch(self._user_agent, url)
