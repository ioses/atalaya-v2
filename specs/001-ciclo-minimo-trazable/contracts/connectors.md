# Contrato: conectores de fuentes

Interfaz común en `src/atalaya/ingest/connectors/base.py`.

```text
class Connector(Protocol):
    def fetch(self, source: Source, since: datetime | None, robots: RobotsPolicy) -> FetchResult

FetchResult
  items: list[RawItem]
  oldest_available_at: datetime | None    # fecha del elemento más antiguo que ofrece la fuente
  blocked_by_robots: int

RawItem
  url: str                     # obligatorio
  title: str
  content: str                 # texto completo (feed o página extraída); obligatorio
  language: str | None         # el del elemento si lo declara; si no, el de la fuente
  published_at: datetime | None   # None → published_status = unknown
```

Reglas:

- `since`: en la primera recogida de la fuente para el tema, `now - initial_window_days`
  (FR-004a); después, la fecha de la última recogida correcta. Los elementos sin fecha de
  publicación se incluyen siempre (no se puede saber si caen fuera).
- Cada URL que el conector descarga (feed, endpoint, página del artículo) se consulta antes en
  `RobotsPolicy`; si está prohibida, no se descarga y suma a `blocked_by_robots`.
- Un error de red, HTTP ≥ 400 en el canal o un feed ilegible → `ConnectorError`; la recogida
  marca la fuente como `failed` y suma a `consecutive_failures`.
- Si una página de artículo falla pero el feed trae texto, se usa el texto del feed; si no hay
  texto, el elemento se descarta (sin contenido no hay evidencia).
- User-Agent: `AtalayaBot/<versión> (+uso local de investigación)`, sin datos personales.
- El conector no decide relevancia, duplicados ni orígenes: eso lo hace el servicio de recogida.

Implementaciones en esta funcionalidad:

| Clase | `channel` | Notas |
|---|---|---|
| `FeedConnector` | `rss` | RSS 2.0 y Atom con `feedparser`; texto completo con `trafilatura` si el feed solo trae resumen |
| `JsonApiConnector` | `api` | GET a `channel_url`; `api_mapping` indica la ruta de la lista (`list_path`) y de título, texto, URL, fecha e idioma. Opcional `full_text_url`: campo con la URL del texto completo, que se descarga (respetando robots.txt) y sustituye al campo de contenido; si falla, se usa el contenido. Para el Federal Register: `raw_text_url`, pedido en la URL del canal con `fields[]` |
