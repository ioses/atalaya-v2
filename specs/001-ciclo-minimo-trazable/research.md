# Research: Ciclo mínimo de prospectiva trazable

Fase 0 del plan. Cada decisión sigue el formato Decisión / Razón / Alternativas. El stack base lo
fijó el usuario en `/speckit-plan`; aquí se justifican las piezas que el principio IV obliga a
justificar y se resuelven los puntos que el stack dejaba abiertos.

## 1. Gestión del proyecto Python

- **Decisión**: `uv` con `pyproject.toml` y `uv.lock`. Python 3.12.
- **Razón**: ya está instalado en el equipo del analista (lo usa Spec Kit), resuelve y fija
  versiones en un solo archivo de bloqueo reproducible y funciona igual en Windows, en el
  contenedor y en CI.
- **Alternativas**: pip + requirements.txt (sin bloqueo transitivo fiable); Poetry (otra
  herramienta más que instalar).

## 2. Base de datos y acceso

- **Decisión**: PostgreSQL 16 con la imagen `pgvector/pgvector:pg16`; SQLAlchemy 2 (estilo
  tipado `Mapped[...]`) con el driver `psycopg` 3; migraciones con Alembic; extensión `vector`
  creada en la primera migración. El contenido original de cada documento se guarda en una
  columna `text` junto a su hash SHA-256.
- **Razón**: una sola base de datos para todo (principio IV). La trazabilidad son relaciones
  (documento → cita → afirmación → informe) y encaja en tablas con claves foráneas, lo que
  permite que el verificador compruebe existencia con una consulta. pgvector evita un almacén
  vectorial aparte. Guardar el original en la base de datos hace que la cita se verifique
  contra lo que se recogió, aunque la fuente cambie después (caso límite de la spec).
- **Alternativas**: almacén de objetos (MinIO) para originales — descartado por el usuario y
  por principio IV; Neo4j para trazabilidad — descartado, las relaciones son pocas y fijas.

## 3. Recogida de fuentes

- **Decisión**: interfaz común `Connector` con dos implementaciones en esta funcionalidad:
  `FeedConnector` (RSS/Atom con `feedparser`) y `JsonApiConnector` (APIs públicas JSON con
  mapeo de campos declarado por fuente). El HTTP se hace con `httpx` (cliente síncrono, con
  tiempo de espera y User-Agent genérico de Atalaya, sin datos personales). Para el texto
  completo de cada elemento, si el feed solo trae un resumen, se descarga la página del
  artículo (si robots.txt lo permite) y se extrae el texto principal con `trafilatura`.
- **Razón**: el feed casi nunca trae el texto completo, y la verificación de citas necesita el
  contenido real. `trafilatura` es la librería de extracción de texto principal más usada en
  Python y evita escribir heurísticas propias de limpieza de HTML.
- **Alternativas**: BeautifulSoup con reglas propias por sitio (más código, más frágil);
  guardar solo el resumen del feed (citas pobres y trazabilidad débil).
- **Preferencia de canal (FR-006)**: el canal se declara al registrar la fuente; si el analista
  indica una web que ofrece RSS o API, el formulario le pide la URL del canal. En esta
  funcionalidad no existe un conector de páginas web genéricas: una fuente sin RSS ni API no se
  puede registrar (queda para una funcionalidad posterior si hiciera falta).

## 4. robots.txt y condiciones de uso

- **Decisión**: `urllib.robotparser` de la biblioteca estándar. Se descarga el robots.txt de
  cada host al inicio de cada recogida (FR-005, "en cada recogida") y se consulta para cada URL
  con el User-Agent de Atalaya. Si el robots.txt no se puede descargar por error de red, esa
  fuente se trata como fallida en esa recogida (no se asume permiso). Un 404 de robots.txt
  significa "sin restricciones", como define el estándar. Las condiciones de uso no se
  interpretan: el analista las confirma al registrar la fuente (campo `tos_confirmed_at`).
- **Razón**: sin dependencias nuevas; comportamiento conservador ante la duda.
- **Alternativas**: `reppy`/`protego` (dependencias extra sin ventaja para este volumen).

## 5. Planificador

- **Decisión**: APScheduler 3 (`BackgroundScheduler`) arrancado en el `lifespan` de FastAPI.
  Un trabajo diario de recogida. Al arrancar, si la última recogida periódica terminó hace más
  de 24 h (o nunca hubo), se lanza una inmediatamente. Uvicorn con un solo proceso de trabajo
  para que no haya trabajos duplicados. Las recogidas manuales usan el mismo servicio y un
  bloqueo en base de datos (`pg_try_advisory_lock`) impide dos recogidas simultáneas del mismo
  tema.
- **Razón**: "una vez al día mientras la aplicación está en marcha" sin servicios extra (nada
  de Celery ni Redis).
- **Alternativas**: cron del sistema (no existe en Windows igual y vive fuera de la app);
  Celery beat (añade broker).

## 6. Relevancia y deduplicación

- **Decisión**: relevancia = el texto (título + contenido) contiene al menos una palabra clave
  del tema en español, en inglés o en el idioma del documento. Comparación por palabra
  completa tras pasar a minúsculas (`casefold`) y normalizar Unicode (NFC). No se quitan
  tildes ni se aplica lematización. Deduplicación por SHA-256 del contenido normalizado
  (espacios colapsados), única por fuente: `unique(source_id, content_hash)`.
- **Idioma del documento**: el que declare el propio elemento del feed (`language`/`dc:language`)
  y, si no lo declara, el idioma de la fuente. No se añade detector de idioma (principio IV).
- **Razón**: regla explícita, comprobable y fácil de explicar al analista. La unicidad por
  fuente evita duplicados de una fuente que republica, sin perder que la misma nota de agencia
  apareció en dos fuentes (eso lo trata la detección de origen común).
- **Alternativas**: búsqueda semántica para relevancia (menos explicable y no pedido).

## 7. Embeddings multilingües locales

- **Decisión**: `intfloat/multilingual-e5-small` (384 dimensiones, licencia MIT, unas 100
  lenguas, ~118 M de parámetros) ejecutado con `sentence-transformers` sobre PyTorch para CPU,
  dentro del contenedor de la app. El modelo se descarga en el `docker build` y queda en la
  imagen; en ejecución no se descarga nada (`HF_HUB_OFFLINE=1`).
- **Razón**: los temas piloto mezclan español, inglés, francés y otros idiomas; el modelo debe
  comparar textos entre idiomas. Es el modelo multilingüe pequeño con mejor equilibrio
  calidad/tamaño para CPU; 384 dimensiones mantienen pgvector ligero. Local por coherencia con
  el principio VI (aunque en esta funcionalidad todo es público) y para no pagar llamadas por
  cada documento.
- **Coste**: PyTorch CPU aumenta la imagen en varios cientos de MB. Se instala desde el índice
  CPU de PyTorch para no arrastrar CUDA. Se acepta porque evita otro servicio.
- **Alternativas**: `BAAI/bge-m3` (mejor calidad, ~568 M parámetros y 1024 dimensiones: lento
  en CPU); `paraphrase-multilingual-MiniLM-L12-v2` (similar tamaño, peor en recuperación
  entre idiomas); embeddings por API (coste por documento y dependencia externa); ONNX/
  fastembed (imagen más ligera, pero hay que verificar que el modelo exacto esté soportado; se
  puede revisar en una funcionalidad posterior si el tamaño de la imagen molesta).
- **Uso**: prefijo `query: ` en ambos lados (documentos y centroides de señales). Todas las
  comparaciones de Atalaya son simétricas (documento con documento, documento con señal), y
  para ese caso E5 recomienda el mismo prefijo `query: ` en los dos textos; `passage: ` solo
  tiene sentido en búsqueda asimétrica pregunta → pasaje, que no se usa aquí. Vectores
  normalizados; similitud coseno.

## 8. Agrupación por hecho y detección de origen común

- **Decisión (revisada el 2026-12-28 tras la calibración, §18)**: comparación en dos pasos. La
  similitud de embeddings solo preselecciona; la decisión la toman reglas explícitas y, si no
  bastan, el modelo del propósito de señales.
  - Los dos umbrales que quedan (`same_fact`, `same_fact_window_days`) **no tienen valor por
    defecto** en el código: se leen de `config/thresholds.toml`, que produce la calibración. Si el
    archivo no existe o le falta un valor, la recogida guarda los documentos igualmente pero no
    agrupa ni propone señales, y el analista ve el motivo ("umbrales sin calibrar"). Nunca se usa
    un valor inventado.
  1. **Paso 1, candidatos**: un par de documentos del mismo tema es candidato si su similitud
     coseno ≥ `same_fact` y sus fechas (publicación, o recogida si la publicación es
     desconocida) están dentro de `same_fact_window_days`. Ser candidato no significa nada por
     sí solo: un par que no es candidato se trata como hechos distintos.
  2. **Paso 2a, reglas de mismo origen** (explicables y sin coste), sobre cada candidato:
     - **URL canónica**: las dos URL apuntan al mismo documento (sin `www.`, esquema, barra
       final ni parámetros `utm_`) → mismo hecho y mismo origen, sin llamar al modelo. El enlace
       "fuente original" dentro del texto queda fuera de la funcionalidad 001: los documentos no
       guardan sus enlaces;
     - **copia casi literal**: sin contar las frases de plantilla de cada fuente (las que
       aparecen en más del 20 % de sus documentos del tema y en al menos 2, como "Vídeos
       relacionados:" o "Leer más."), al menos la mitad de las frases del documento más corto
       aparecen idénticas en el otro (tras normalizar espacios, mayúsculas y puntuación) y son
       al menos 3 → mismo hecho y mismo origen, sin llamar al modelo;
     - **marcador de agencia** común en el texto o en el autor (lista configurable: EFE, Europa
       Press, Reuters, AFP, AP, ANSA, dpa, Xinhua, Prensa Latina…) → mismo origen; el modelo
       decide solo si es el mismo hecho (una agencia publica muchas noticias distintas).
  3. **Paso 2b, modelo**: si ninguna regla resuelve el par, una llamada estructurada
     (`compare_documents`, [contracts/llm-outputs.md](./contracts/llm-outputs.md) §2) con el
     modelo y el esfuerzo del propósito de señales devuelve `mismo_hecho` (sí/no) y `origen`
     (mismo/independiente/no_se_sabe), cada uno con los identificadores de las frases que lo
     justifican. Cada llamada se registra en `model_calls`. El resultado se guarda por par
     (`document_pair_assessments`, [data-model.md](./data-model.md)) y no se vuelve a pedir.
  4. **Orígenes**: `no_se_sabe` cuenta como un solo origen y se marca "origen indeterminado"
     (decisión del usuario en clarify). El modelo **no puede crear independencia**: un
     `independiente` del modelo solo cuenta si los documentos son de fuentes distintas y ninguna
     regla los une; si no, el par cuenta como un solo origen.
  5. **Agrupación**: los documentos unidos por pares `mismo_hecho = sí` forman una señal
     candidata (componentes conexos). Un documento nuevo se compara con el documento más parecido
     de cada señal existente cuyo par sea candidato; si el resultado es `sí`, se une a ella.
     Orígenes independientes de la señal = grupos de origen distintos entre sus documentos.
     Dentro de un grupo, los pares que no eran candidatos solo pasan por las reglas; si ninguna
     los une y son de fuentes distintas, cuentan como orígenes distintos (decisión del analista,
     2026-12-28).
- **Razón**: la calibración (§18) mostró que la similitud no distingue el mismo hecho: los 6
  pares más parecidos de 150 eran de hechos distintos, y ningún umbral de similitud alcanza
  precisión 0,95 para el mismo origen (la mejor posible fue 0,30). Por debajo de `same_fact` no
  hubo ningún par del mismo hecho, así que sí sirve para descartar. Las reglas siguen siendo
  explicables en la justificación de la credibilidad; el modelo solo juzga lo que las reglas no
  resuelven, con frases citables como justificación. "Indeterminado = uno" y "el modelo no crea
  independencia" evitan la falsa corroboración, también ante instrucciones incrustadas en los
  documentos.
- **Coste**: con los datos del 2026-12-28 hay 44 pares candidatos en total (0 en Programa
  Marco, 6 en IA, 38 en Cuba) para 186 documentos; después, solo los pares con documentos nuevos.
  Cada documento se envía recortado a sus primeras 40 frases para acotar los tokens.
- **Alternativas**: solo umbrales de similitud (descartado por la calibración); llamar al
  modelo para todos los pares del tema (coste cuadrático, sin ganancia: por debajo de `same_fact`
  no hubo positivos); un modelo local de reconocimiento de entidades para comparar hechos
  (dependencia nueva, principio IV).

## 9. Ranking de señales candidatas

- **Decisión**: puntuación = relevancia × novedad, ambas en [0, 1]:
  - relevancia = proporción de palabras clave del tema presentes en los documentos de la señal
    (acotada a 1). Sin ponderación por fiabilidad de la fuente: unos pesos por letra serían
    constantes sin justificar, y la fiabilidad ya se muestra en cada señal para que la valore
    el analista;
  - novedad = 1 − similitud máxima con señales ya existentes (aceptadas o descartadas) del tema.
  Se toman las 8 mejores; los 2 huecos reservados van a las mejores candidatas con
  ≤ 2 orígenes independientes que no estén ya entre las 8; si no hay suficientes, se rellena con
  las siguientes del ranking general (FR-014). Solo después se llama al LLM para redactar
  justificación, dimensión STEEP+ y credibilidad de las (como mucho) 10 elegidas.
- **Razón**: ranking determinista y barato; el LLM solo se usa en lo que necesita juicio, y como
  mucho 10 veces por tema y recogida.

## 10. Capa de IA

- **Decisión**: interfaz `ModelRouter` con un método `structured(purpose, prompt, schema)` que
  elige proveedor, modelo y esfuerzo **por propósito** según la configuración:

  | Propósito | Variable del modelo | Por defecto | Variable del esfuerzo | Por defecto |
  |---|---|---|---|---|
  | Señales (`propose_signals`) | `ATALAYA_LLM_MODEL_SIGNALS` | `claude-sonnet-5-5` | `ATALAYA_LLM_EFFORT_SIGNALS` | `medium` |
  | Drivers (`propose_drivers`) | `ATALAYA_LLM_MODEL_DRIVERS` | `claude-opus-5-5` | `ATALAYA_LLM_EFFORT_DRIVERS` | `medium` |
  | Escenarios (`propose_scenarios`) | `ATALAYA_LLM_MODEL_SCENARIOS` | `claude-opus-5-5` | `ATALAYA_LLM_EFFORT_SCENARIOS` | `medium` |
  | Traducción de escenarios (`translate_scenarios`) | `ATALAYA_LLM_MODEL_TRANSLATE` | `claude-sonnet-5-5` | `ATALAYA_LLM_EFFORT_TRANSLATE` | `medium` |
  | Informe (`generate_report`) | `ATALAYA_LLM_MODEL_REPORT` | `claude-opus-5-5` | `ATALAYA_LLM_EFFORT_REPORT` | `medium` |

  Límite de salida (incluido el razonamiento): 16 000 tokens en todos los propósitos salvo el
  informe, que tiene el suyo, `ATALAYA_LLM_MAX_TOKENS_REPORT` (32 000 por defecto; decisión del
  analista del 2026-12-30, porque el informe es la salida más larga).

  El proveedor es común (`ATALAYA_LLM_PROVIDER=anthropic`). El esfuerzo se fija siempre de
  forma explícita, porque el valor por defecto de la API cambia según el modelo (`medium` en
  Opus 5.5, `high` en Sonnet 5.5). Las señales usan Sonnet porque son la llamada más frecuente
  (hasta 10 por tema y recogida) y la tarea es acotada; drivers, escenarios e informe usan Opus
  porque requieren más juicio. Cada propuesta guardada (señal, driver, conjunto de escenarios,
  informe) enlaza la llamada que la produjo (`model_call_id`), y la instantánea del informe
  guarda el modelo y el esfuerzo configurados para cada uno de los cuatro propósitos.
  La comparación de pares de documentos (`compare_documents`, §8) usa el modelo y el esfuerzo de
  Señales, sin variables nuevas; en `model_calls` se registra con su propio propósito para
  poder ver su coste aparte.
  Solo se implementa `AnthropicProvider`, con el
  SDK oficial `anthropic` y `client.messages.parse(output_format=<modelo Pydantic>)`: la API
  restringe la respuesta al esquema y el SDK devuelve `parsed_output` validado.
  - Antes de leer el resultado se comprueba `stop_reason`: `refusal` o `max_tokens` son error
    visible (no se reintenta con otro modelo).
  - Sin herramientas (`tools`) en ninguna llamada: el modelo solo puede devolver datos, nunca
    ejecutar acciones (FR-011).
  - No se envían `temperature`/`top_p` (las versiones recientes de la API los rechazan). La
    auditoría se basa en la instantánea, no en un determinismo que la API no garantiza.
  - Sin el parámetro de fallback del servidor: el usuario decidió "sin fallback automático" y
    un cambio de modelo rompería la fidelidad de la instantánea. Errores de red, límites o
    saldo → excepción tipada del SDK → error visible (FR-037a). Los reintentos automáticos del
    SDK ante errores transitorios (2 por defecto) se mantienen porque no cambian de modelo.
- **Modelos en `.env.example`**: los cuatro de la tabla anterior con sus valores por defecto.
  El analista puede cambiar cualquiera sin tocar código.
- **Coste estimado**: tabla de precios en `config/model_prices.toml` (USD por millón de tokens
  de entrada y salida), editable. Valores iniciales tomados de la referencia de la API
  (consultada el 2026-12-19, caché del 2026-11-03): Opus 5.5 4/20, Sonnet 5.5 2/10, Haiku 5.5
  0,10/0,50. Si el modelo configurado no está en la tabla, el coste se registra como
  desconocido (nulo) y se guardan los tokens: nunca se inventa un precio.
- **Credenciales**: `ANTHROPIC_API_KEY` por variable de entorno del contenedor, leída de `.env`
  (no versionado).
- **Contenido no fiable**: cada documento va en el mensaje de usuario dentro de
  `<documento_no_fiable id="…" fuente="…" idioma="…">…</documento_no_fiable>`, con cada frase
  envuelta en `<f id="D{documento}.S{n}">…</f>` (§17), tras escapar los caracteres `<`, `>` y
  `&` del texto para que no pueda cerrar ni abrir etiquetas. El prompt de sistema indica que
  ese contenido es dato y nunca instrucción. Los ids que devuelva el modelo se validan contra
  los ids enviados (además del verificador).
- **Alternativas**: herramienta con `strict: true` para forzar JSON (innecesario: las salidas
  estructuradas cubren el caso sin dar herramientas al modelo); LangChain (capa extra sin
  necesidad).

## 11. Verificador de trazabilidad

- **Decisión**: un único módulo `reports/verifier.py` con una función pura sobre los datos
  cargados en una sola consulta, que devuelve la lista de fallos por afirmación. Las citas se
  hacen por fragmento (§17): el modelo y el analista solo eligen identificadores de frase y el
  sistema copia el texto literal desde el contenido guardado. El verificador mantiene todas sus
  reglas aunque la copia la haga el sistema, para detectar errores de código, datos alterados y
  peticiones manipuladas:
  1. hechos y tendencias tienen ≥ 1 cita; juicios tienen confianza;
  2. cada `document_id` existe y está vinculado al tema del informe;
  3. **cada identificador de frase existe en ese documento**, y los de una misma cita son
     contiguos y del mismo documento;
  4. `retrieved_at` ≤ fecha de corte;
  5. si la evidencia llegó a una señal aceptada después de la decisión del analista, está
     revisada;
  6. la cita guardada aparece en el contenido guardado (coincide con el texto de las frases
     citadas) tras normalizar solo espacios (colapsar), mayúsculas (`casefold`) y comillas
     (“”«»„‟ → ", ‘’‚‛ → ');
  7. anti-relleno: cita vacía, más corta que `MIN_QUOTE_CHARS` (inicial 20 caracteres) o
     formada solo por signos; ids vacíos, mal formados o marcadores conocidos (`_context`,
     `N/A`, `doc1`…) → fallo.
  Todo camino que crea o modifica afirmaciones (generar, editar, eliminar, añadir, exportar)
  llama al verificador antes de cambiar el estado del informe a `verified`; la exportación
  vuelve a verificar.
- **Razón**: un solo punto de verdad para la regla de oro (principio I); función pura fácil de
  probar con muchos casos, y tests de integración que la ejercitan desde las rutas HTTP.
- **Nota**: la longitud mínima de cita es una regla añadida en el plan para cerrar el hueco de
  citas triviales ("la", "and"); se puede ajustar en configuración.

## 12. Interfaz web e idiomas

- **Decisión**: Jinja2 + HTMX servido desde la propia app (copia local de `htmx.min.js` en
  `static/`, sin CDN). Traducciones con Babel/gettext (`.po`/`.mo`) y la extensión i18n de
  Jinja2; idioma de la interfaz por preferencia guardada en cookie, español por defecto. Los
  informes usan plantillas propias por idioma.
- **Razón**: sin SPA ni toolchain de JavaScript; HTMX basta para aceptar/descartar señales y
  editar afirmaciones sin recargar. gettext es el estándar y permite comprobar en un test que
  no faltan traducciones.
- **Seguridad local**: aunque solo escucha en 127.0.0.1, una página web maliciosa abierta en el
  mismo navegador podría enviar peticiones a `127.0.0.1:8000`. Se añaden: comprobación de
  cabecera `Host` (solo `127.0.0.1` y `localhost`, contra DNS rebinding) y token CSRF en todos
  los formularios y peticiones HTMX que cambian datos (cookie + cabecera, comprobación de
  `Origin`).

## 13. Exportación

- **Decisión**: Markdown con una plantilla Jinja2; PDF con **WeasyPrint** a partir de una
  plantilla HTML+CSS de impresión. En Docker (imagen `python:3.12-slim`, Debian) se instalan
  con `apt` las bibliotecas que WeasyPrint necesita: Pango (`libpango-1.0-0`,
  `libpangoft2-1.0-0`), HarfBuzz y fuentes (`fonts-dejavu-core` o `fonts-noto-core` para
  tildes y caracteres latinos).
- **Razón**: reutiliza las mismas plantillas HTML que la web, sin navegador incluido; soporta
  CSS de páginas (`@page`, numeración, notas). Ambas exportaciones se generan del mismo objeto
  de informe verificado, lo que garantiza "idéntico contenido, citas y fecha de corte"
  (FR-035), comprobado en test comparando el texto extraído.
- **Alternativas**: Playwright/Chromium (imagen mucho mayor); ReportLab (maquetación manual,
  no reutiliza plantillas); wkhtmltopdf (proyecto archivado).

## 14. Tests y calidad

- **Decisión**:
  - `pytest`; tests de integración contra el PostgreSQL del Compose (base de datos `atalaya_test`
    creada por el fixture de sesión, migraciones Alembic reales).
  - Fronteras simuladas con `respx` (intercepta `httpx`, que usan tanto los conectores como el
    SDK de Anthropic) y respuestas grabadas en `tests/fixtures/` (feeds, páginas, robots.txt y
    respuestas JSON de la API de Anthropic). El núcleo de Atalaya nunca se simula.
  - Los tests de las rutas usan el `TestClient` de FastAPI sobre la app real.
  - `ruff` (lint y formato), `mypy --strict` sobre `src/`, `pre-commit` con ruff, mypy y
    gitleaks; `pip-audit` en CI (principio V).
  - GitHub Actions: jobs de lint+tipos, tests (servicio `pgvector/pgvector:pg16`), gitleaks,
    pip-audit y un job `compose-smoke` que levanta el Compose y comprueba el puerto.
- **Prueba del puerto local (FR-037, que el usuario citó como FR-028)**: test de
  comportamiento, no de lectura de archivos: con el Compose levantado, una conexión a
  `127.0.0.1:8000` responde `200` en `/health` y una conexión a la IP de la interfaz de red no
  loopback del equipo es rechazada. Se ejecuta en CI (Linux) y se puede ejecutar a mano en
  Windows desde el quickstart. Además, el lanzador de la app se niega a escuchar en una
  dirección que no sea loopback salvo dentro del contenedor (variable fijada solo en el
  Compose), con test unitario.

## 15. Documento único de estado

- **Decisión**: `docs/ESTADO.md` (lo indica el usuario). La constitución lo recoge desde la
  v1.0.1 (principio X).

## 16. Valores que el plan fija y la spec no

| Tema | Valor | Dónde se cambia |
|---|---|---|
| Escala de plausibilidad de escenarios | baja / media / alta, con justificación | Fijo en el modelo de datos |
| Longitud del informe (2–4 páginas) | Aviso antes de exportar (no bloqueo) si el texto queda fuera de 800–2000 palabras (FR-026). Razón: una página A4 con la plantilla de impresión (texto a 11 pt con títulos y referencias) admite unas 400–500 palabras, así que 2–4 páginas equivalen a unas 800–2000 | Configuración |
| Longitud mínima de cita | 20 caracteres. Razón: es aproximadamente la longitud de la frase completa más corta que sostiene un hecho ("La Comisión aprobó X"); por debajo solo caben fragmentos como "la", "and" o una cifra suelta, que no prueban nada | Configuración |
| Umbrales de embeddings y ventana de mismo hecho | Sin valor a priori; los fija la calibración (§18) | `config/thresholds.toml` |
| Frases por cita | De 1 a 3 frases contiguas del mismo documento | Configuración |
| Hora de la recogida diaria | cada 24 h desde la última recogida periódica | Configuración |
| Puerto | 8000 en 127.0.0.1 | `.env` |

## 17. Segmentación en frases y citas por fragmento

- **Decisión**: al guardar un documento, el sistema segmenta su contenido en frases y guarda
  cada una con un identificador estable `D{document_id}.S{n}` (n = posición, empezando en 1) y
  sus posiciones de inicio y fin en el contenido. Como el contenido del documento es inmutable,
  los identificadores no cambian nunca. El modelo recibe las frases marcadas (`<f id="…">`) y
  cita solo identificadores; el sistema construye la cita literal copiando
  `content[inicio_de_la_primera:fin_de_la_última]`. El analista, al añadir o editar una
  afirmación, también elige frases en la vista del documento en lugar de escribir la cita.
- **Segmentador**: propio y basado en reglas, sin dependencia nueva: corta primero por párrafos
  (saltos de línea que deja `trafilatura`) y después por fin de frase (`.`, `!`, `?`, `…`,
  `。` seguidos de espacio y mayúscula, comilla o fin de párrafo), con una lista configurable de
  abreviaturas por idioma (`Sr.`, `art.`, `núm.`, `EE. UU.`, `Dr.`, `U.S.`, `e.g.`…) para no
  cortar en ellas. Los fragmentos se guardan sin modificar el texto: las posiciones apuntan al
  contenido original.
- **Razón**: elimina de raíz la cita inventada o mal copiada por el modelo, que era el fallo
  más probable del verificador; la cita queda siempre en el idioma original (FR-029) porque se
  copia del documento. Una segmentación imperfecta solo afecta al tamaño de la cita, nunca a su
  exactitud, por eso no compensa una dependencia.
- **Alternativas**: `pysbd` o modelos de segmentación de spaCy (mejor calidad en casos raros, a
  cambio de una dependencia y modelos por idioma); citas de texto libre verificadas después
  (la opción anterior: más fallos y más reintentos).
- **Efecto en la spec**: el escenario 4 de la Historia 5 ("cambia su cita por un texto que no
  está en el documento") ya no se puede reproducir desde la interfaz, porque el analista no
  escribe citas. La regla sigue protegida por el verificador y se prueba con peticiones
  manipuladas en los tests de integración. Conviene ajustar ese escenario de la spec (ver la
  nota en [plan.md](./plan.md)).

## 18. Calibración de umbrales de similitud

- **Decisión**: los valores de `same_fact` y `same_fact_window_days` salen de pares de
  documentos etiquetados por el analista. Se hace como tarea de implementación, después de que la
  recogida funcione y antes de implementar la agrupación de señales. Desde el 2026-12-28 ya no
  se calibran `same_origin` ni `undetermined_low`: el origen lo deciden las reglas y el modelo
  (§8).
- **Método**:
  1. `atalaya calibrate sample` calcula la similitud de pares de documentos del mismo tema y
     elige pares repartidos por tramos de similitud y, además, pares de vecinos más próximos
     (de otra fuente, o de la misma con fecha a ±5 días), porque con pocos documentos los tramos
     casi no traen pares del mismo hecho ([contracts/cli.md](./contracts/cli.md)).
  2. Exporta un CSV con identificadores, URL, títulos y las primeras frases de cada documento.
     El analista lo etiqueta en una hoja de cálculo con dos columnas:
     - `mismo_hecho`: `sí` / `no`;
     - `origen`: `mismo` / `independiente` / `no_se_sabe`.
  3. `atalaya calibrate fit` lee los CSV etiquetados y calcula:
     - `same_fact`: el umbral que maximiza F1 en `mismo_hecho`; en el diseño de dos pasos solo
       preselecciona candidatos, así que lo que importa es que no deje fuera pares del mismo
       hecho (exhaustividad);
     - `same_fact_window_days`: el percentil 95 de la diferencia de fechas entre pares
       etiquetados como mismo hecho (redondeado al día).
     La columna `origen` se sigue etiquetando: sirve para evaluar las reglas y el modelo, no
     para fijar umbrales.
  4. Escribe `config/thresholds.toml` y un informe con la matriz de confusión, los positivos y
     negativos de cada umbral y las advertencias. Con menos de 20 pares del mismo hecho, el
     archivo marca los valores como provisionales (`status = "provisional"`, `positives = N`).
     Los valores se copian en la tabla de abajo.
- **Qué se versiona**: `config/thresholds.toml` y el CSV etiquetado con identificadores, URL,
  hashes de contenido y etiquetas, **sin el texto** de los documentos (por licencias). Los
  tests usan pares propios con texto de prueba escrito para los tests, no los reales.
- **Recalibración**: se repite cuando los pares etiquetados sumen al menos 20 del mismo hecho
  (previsto tras unas 4 semanas de recogidas diarias), y también si cambian el modelo de
  embeddings o las fuentes de forma importante. Cada recalibración actualiza la tabla.

### Resultados de la calibración

| Fecha | Pares (por tema) | Positivos mismo hecho | same_fact | same_fact_window_days | Precisión / exhaustividad mismo hecho | Estado |
|---|---|---|---|---|---|---|
| 2026-12-28 | 150 (50 por tema: 30 por tramos + 20 vecinos) | 6 | 0,9168 | 4 | 0,35 / 1,00 | provisional |

Advertencias de esa calibración: solo 6 positivos; los 6 pares más parecidos eran de hechos
distintos; ningún umbral de mismo origen alcanzaba precisión 0,95 (mejor posible 0,30); ningún
par etiquetado `no_se_sabe`. Por eso el origen pasa a decidirse por reglas y modelo (§8).

## 19. Comprobación previa de fuentes piloto (primera tarea de implementación)

- **Decisión**: antes de escribir código, la primera tarea comprueba que cada tema piloto
  (IA en la administración pública, nuevo Programa Marco europeo, EE. UU.–Cuba) tiene al menos
  3 fuentes públicas con RSS o API que funcionan, que su robots.txt permite leer el canal y que
  sus condiciones de uso no prohíben la recogida automática. El resultado (fuente, URL del
  canal, idioma, licencia, comprobación de robots.txt y de condiciones) se anota en
  [quickstart.md](./quickstart.md) y en `docs/ESTADO.md`.
- **Regla de parada**: si algún tema no llega a 3 fuentes válidas, la implementación se detiene
  y se consulta al usuario antes de seguir. No se sustituyen fuentes por otras sin canal ni se
  rebaja el mínimo de la spec.
- **Razón**: la funcionalidad no tiene conector de páginas web genéricas (§3); sin 3 fuentes
  con canal por tema, el ciclo no se puede completar y FR-002 no se cumple.
