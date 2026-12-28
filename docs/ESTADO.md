# Estado del proyecto Atalaya

Documento único de estado (constitución, principio X). Debe coincidir con el código: si dice
algo que no se puede demostrar, es un defecto. Cada entrada indica con qué se verificó.

Última actualización: 2026-12-27 · Funcionalidad en curso: 001 (ciclo mínimo trazable),
rama `001-ciclo-minimo-trazable`. Hechas: Preparación (T001–T010), Base común (T011–T030),
Historia 1, temas y fuentes (T031–T036), e Historia 2 hasta la recogida (T037–T050).

## Verificado (con evidencia)

- **T001, fuentes piloto (2026-12-20)**: cada tema tiene al menos 3 fuentes públicas con RSS o
  API que responden, robots.txt permitido y condiciones de uso compatibles: Programa Marco 5,
  IA en la administración pública 3, EE. UU.–Cuba 4. Verificado con descargas reales de cada
  canal, `urllib.robotparser` y lectura de los avisos legales (los del Parlamento Europeo y del
  Federal Register, revisados por el analista en el navegador). Detalle en
  `specs/001-ciclo-minimo-trazable/quickstart.md`, "Fuentes piloto verificadas".
- **T002–T003, proyecto y dependencias (2026-12-20)**: `uv lock` resuelve los paquetes;
  PyTorch instalado desde el índice de CPU (`torch 2.16.0+cpu`). Esqueleto según `plan.md`.
- **T004, imagen (2026-12-20)**: `docker compose build` correcto. Dentro del contenedor: usuario
  uid 1000 (no root), `HF_HUB_OFFLINE=1`, `torch 2.16.0+cpu` sin CUDA, el modelo
  `multilingual-e5-small` carga sin red (384 dimensiones) y WeasyPrint 70.0 genera un PDF con
  tildes. Tamaño de la imagen: 5,49 GB.
- **T005, Compose (2026-12-20)**: PostgreSQL 16.16 arranca sano; `CREATE EXTENSION vector`
  (pgvector 1.0.0) y una distancia coseno funcionan; el puerto 5432 no se publica fuera de la
  red de Docker. El puerto de `app` se publica solo en 127.0.0.1 (`docker port` →
  `127.0.0.1:8765`; `netstat` → `127.0.0.1:8765 LISTENING`); responde HTTP 200 desde 127.0.0.1
  y rechaza la conexión desde las tres IP de red del equipo. Sin `POSTGRES_PASSWORD` el Compose
  se niega a arrancar.
- **T006, T007, T009, T010 (2026-12-20)**: `.env` ignorado por git y `.env.example` versionado;
  `uv run pre-commit run --all-files` pasa (gitleaks, ruff lint, ruff formato, mypy).
- **T011–T030, Base común (2026-12-20)**:
  - `docker compose run --rm app pytest -v` → 46 passed (configuración, arranque solo en
    loopback, Host/CSRF/Origin, `/health` con y sin base de datos, idioma ES/EN, delimitado de
    contenido no fiable, routing por propósito y registro de llamadas, página `/model-calls`,
    migraciones iguales a los modelos y extensión `vector` instalada).
  - `uv run pytest -m smoke tests/smoke -v` con el Compose levantado (`ATALAYA_PORT=8765`) →
    2 passed: `/health` responde en 127.0.0.1 y se rechaza desde las demás interfaces.
  - `docker compose up -d --wait` → `app` y `db` healthy; `curl http://127.0.0.1:8765/health` →
    `{"status":"ok","db":"ok"}`; la base de datos real está en la migración `0002`.
  - `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy` y
    `uv run pre-commit run --all-files` sin errores.

- **T031–T036, Historia 1 (2026-12-20)**:
  - `docker compose run --rm app pytest -v` → 68 passed: 10 de temas y 8 de fuentes (escenarios
    1–5 y 7–9 de la Historia 1: 3–6 fuentes, palabras clave ES/EN obligatorias, palabras clave
    en idiomas de las fuentes, licencia "desconocida", canal RSS/API con mapeo, periodo inicial
    30/90, edición), más 4 que protegen la función interna del SDK de Anthropic con la que se
    genera el esquema de salida.
  - Migración `0003` aplicada en la base real; `/`, `/sources`, `/sources/new` y `/topics/new`
    responden HTTP 200 en `127.0.0.1:8765`.
  - `uv run mypy`, `uv run pre-commit run --all-files` y la prueba del puerto local
    (`-m smoke`, 2 passed) sin errores.
  - El escenario 6 (una fuente sin condiciones confirmadas no se recoge) se prueba con la
    recogida, en la Historia 2.

- **T037–T050, recogida (2026-12-27)**:
  - `docker compose run --rm app pytest -q` → 122 passed (segmentación, relevancia con siglas
    con puntos, robots.txt, conectores RSS/Atom/API con texto completo, recogida por la ruta real,
    planificador, limpieza de bytes NUL, rendimiento lineal de la segmentación).
  - Migración `0004` aplicada en la base real.
  - Datos reales en la app: 12 fuentes y 3 temas dados de alta por HTTP (2026-12-27). Recogidas
    reales: 120 documentos guardados, 0 fallos, 0 bloqueos por robots.txt. Detalle por fuente en
    `/topics/{id}/runs/{id}`.
  - El Federal Register guarda el texto completo (`raw_text_url`): 17 documentos de IA y 8 de Cuba.

- **Ajustes previos a la calibración (2026-12-28)**, 124 passed:
  - Planificador: la recogida inicial de un tema cuenta como periódica para el siguiente disparo
    (test `test_la_recogida_inicial_cuenta_como_periodica`).
  - Recogida: si el tema se edita después de su última recogida, la siguiente revisa de nuevo
    todo el periodo inicial con la configuración nueva; la deduplicación evita repetidos
    (test `test_tras_editar_el_tema_se_revisa_de_nuevo_todo_el_periodo_inicial`).
  - Datos de la app: Programa Marco con 90 días y palabras clave "research and innovation",
    "research programme" e "investigación e innovación" (recogida 11: 14 documentos nuevos);
    Cuba con "Marco Rubio" en lugar de "Rubio".

- **T051–T054, comandos de calibración (2026-12-28)**: 134 passed (embeddings reales con
  prefijo `query:` en ambos lados, 384 dimensiones; muestreo por tramos con pares de fuentes
  distintas; ajuste de los cuatro umbrales con el método de research.md §18; CSV con `;`).
  `atalaya calibrate sample --topic N` generó 30 pares por tema en `calibration/` (ignorados por
  git) y calculó el embedding de los 134 documentos que no lo tenían. Federal Register IA filtra
  ahora por tipo (RULE, PRORULE, PRESDOCU).

- **Calibración con vecinos más próximos (2026-12-28)**, 140 passed:
  - Etiquetados los 90 pares por tramos, solo 1 es del mismo hecho: los tramos no bastan con
    este volumen. `calibrate sample` añade ahora pares de vecinos más próximos (`--neighbors`,
    20 por defecto): de otra fuente, o de la misma con fecha a ±5 días; mayor similitud primero.
    No repite pares de CSV existentes y nunca sobrescribe un CSV (usa `-2`, `-3`…).
  - Generados `pares-nuevo-programa-marco-europeo-2026-12-28-2.csv` (20 pares, 0,86–0,90) y
    `pares-movimientos-de-ee-uu-respecto-a-cuba-2026-12-28-2.csv` (20 pares, 0,91–0,95), ya
    etiquetados por el analista.
  - IA: periodo inicial ampliado a 90 días por la ruta de edición; recogida 17 guardó 24
    documentos nuevos del Federal Register (el tema pasa de 27 a 51). Generado
    `pares-ia-en-la-administracion-publica-2026-12-28-2.csv` (20 pares, 0,90–0,95; 7 incluyen
    algún documento anterior al filtro). Pendiente de etiquetar; `calibrate fit` no ejecutado.
  - `calibrate fit --dry-run` con los 6 CSV (150 pares, 6 del mismo hecho, 4 «mismo»), 143
    passed: same_fact 0,9168 (precisión 0,35, exhaustividad 1,00), ventana 4 días, same_origin y
    undetermined_low no se pueden fijar (mejor precisión posible para «mismo»: 0,30). Los 6 pares
    más parecidos son de hechos distintos. `config/thresholds.toml` no escrito, pendiente de la
    revisión del analista.
  - Federal Register IA sustituida en el tema IA por dos fuentes nuevas (fiabilidad A):
    13 "documentos presidenciales" (término + PRESDOCU) y 14 "agencias tecnológicas" (término +
    NIST, OSTP, GSA, OMB). La fuente 8 queda desvinculada del tema; sus 41 documentos siguen en
    la base y en el tema. Recogida 18: 1 documento nuevo de cada una. El 201 (fuente 14) es el
    mismo documento que el 115 (fuente 8): la deduplicación es por fuente.
  - Comparación en dos pasos aprobada por el analista (research.md §8, §18;
    contracts/llm-outputs.md §2; data-model.md `document_pair_assessments`; tasks T055–T061,
    T093) e implementada (ver abajo).
  - Recogidas diarias automáticas 14–16 (19:35): Cuba guardó 26 documentos nuevos; Granma falló
    al leer robots.txt (error TLS, primer fallo seguido).
  - Recogida: si una fuente se edita después de su última recogida correcta, esa fuente revisa
    de nuevo todo el periodo inicial (test
    `test_tras_editar_una_fuente_esa_fuente_revisa_de_nuevo_todo_el_periodo_inicial`). Antes el
    filtro nuevo del Federal Register solo se habría aplicado a documentos futuros.
  - Recogida 13 de IA con el filtro nuevo: el Federal Register devuelve 7 documentos en 30 días,
    los 7 ya guardados; 0 nuevos.

- **Historia 2, señales (T055–T063), 2026-12-28**: 174 passed, ruff y mypy sin errores.
  - T055: `calibrate fit` calcula solo `same_fact` y `same_fact_window_days`; con menos de 20
    positivos los marca como provisionales. `config/thresholds.toml` escrito con 150 pares, 6
    positivos: `same_fact = 0.9168`, `same_fact_window_days = 4`, `status = "provisional"`.
    Copias sin texto de los 6 CSV e informe en `calibration/` (pendientes de commit).
  - Migración `0005`: `signals`, `signal_evidence`, `document_pair_assessments` y el propósito
    `compare_documents` en `model_calls` (test `test_modelos_y_migraciones_no_difieren`). No
    aplicada todavía en la base real (la app en marcha es la imagen anterior).
  - Comparación en dos pasos (research.md §8): candidatos por similitud y ventana; reglas (URL
    canónica, copia casi literal, marcador de agencia); llamada `compare_documents` con el modelo
    de señales; resultado guardado por par. tests/unit/test_origins.py,
    tests/unit/test_grouping_ranking.py.
  - Propuesta tras cada recogida (manual y diaria), ranking 8 + 2, redacción con
    `propose_signals`, aceptar, descartar, revisar evidencia nueva y crear señal del analista;
    avisos de fuente dominante, fuentes degradadas y señales pendientes de revisión en la vista
    del tema. tests/integration/test_signals.py (11 tests, Anthropic simulado en su frontera).

## No verificado

- **Señales con datos reales**: ninguna llamada real a Anthropic todavía; pendiente de la
  confirmación del analista (coste). T058 sigue abierta por la grabación de una respuesta real
  como fixture.
- **Regla de copia casi literal con documentos muy cortos**: con 2 frases, una frase común
  (p. ej. "Leer más.") basta para "mismo origen". No se ha visto en datos reales.
- **"Enlace fuente original"** (research §8): los documentos no guardan los enlaces del texto,
  así que la regla de URL canónica solo compara las URL de los documentos.

- **Federal Register por agencias** (propuesta, sin aplicar): ids de la API `/agencies`: NIST 352
  (`national-institute-of-standards-and-technology`), OSTP 464
  (`science-and-technology-policy-office`), GSA 210 (`general-services-administration`), OMB 280
  (`management-and-budget-office`). La API combina con AND condiciones distintas (término + tipo
  PRESDOCU + agencias da 0 resultados), así que harían falta dos fuentes. Volumen bajo: 1
  documento en 90 días en cada consulta.

- **API del Federal Register**: su documentación web bloquea lectores automáticos; no se ha
  podido confirmar si existe búsqueda solo por título. Los filtros `conditions[type][]` (RULE,
  PRORULE, NOTICE, PRESDOCU) sí funcionan, comprobado con la API.

- **CI** (T008): el flujo de GitHub Actions no se ha ejecutado todavía (no se ha hecho push).
- **Imagen base**: el editor avisa de 2 vulnerabilidades críticas y 1 alta en `python:3.12-slim`;
  sin revisar.
- **Respuestas de Anthropic en los tests**: `tests/fixtures/anthropic/` contiene respuestas
  escritas a mano con la forma de la API, no grabadas de llamadas reales.
- **Logs de migración**: `migrations/env.py` no carga la configuración de logging, así que
  `alembic upgrade head` no deja traza en los logs del contenedor (la migración sí se aplica).

## Conocido como roto

- **Catálogo en inglés incompleto**: en `src/atalaya/web/i18n/en/LC_MESSAGES/messages.po`, 109
  de los 141 mensajes anteriores a las señales tienen como traducción el texto en español: la
  interfaz en inglés sale casi toda en español (principio IX). Los 63 mensajes nuevos de señales
  sí están traducidos. Se corrige en T087.

- La app en marcha usa la imagen anterior a las señales: con `config/thresholds.toml` ya escrito,
  sus recogidas registran un error de señales hasta que se reconstruya la imagen.

## Notas de entorno

- En el equipo del analista, el puerto 8000 lo usa otro proyecto (`cuadernos-aventura`); para
  Atalaya hay que fijar `ATALAYA_PORT` (por ejemplo 8765) en `.env`.
- `uv` necesita `--system-certs` (o `UV_SYSTEM_CERTS=1`) en este equipo porque algo inspecciona
  el tráfico TLS.

## Decisiones pendientes de revisar

- Fuentes con licencia "desconocida" (EARTO, Granma, CiberCuba): uso local y privado; solo citas
  breves con enlace; revisar en la funcionalidad 002.
- EUA permite solo uso no comercial: revisar si Atalaya pasa a uso comercial.

## Incidencias de datos

- 2026-12-27: la recogida automática de arranque guardó 6 documentos del Federal Register solo con
  el resumen, antes de cambiar su mapeo al texto completo. Se borraron esos 6 documentos y sus 2
  registros de recogida para que esas fuentes volvieran a recoger 30 días con texto completo.
- 2026-12-27: una recogida falló con HTTP 500 por bytes NUL en un texto real; se deshizo entera.
  Corregido (limpieza de caracteres de control) y con test de regresión.
- 2026-12-28: 10 documentos del Federal Register IA (ids 113, 115, 116, 117, 119, 123, 125,
  126, 127, 128) no cumplen el filtro nuevo por tipo (comprobado contra la API). Solo están en el
  tema IA y aparecen en 17 de los 30 pares de IA ya etiquetados. Sin borrar: pendiente de la
  decisión del analista. Decisión: se conservan.
