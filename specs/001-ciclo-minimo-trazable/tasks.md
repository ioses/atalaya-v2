---

description: "Lista de tareas de la funcionalidad 001: ciclo mínimo de prospectiva trazable"
---

# Tasks: Ciclo mínimo de prospectiva trazable

**Input**: Design documents from `/specs/001-ciclo-minimo-trazable/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md

**Tests**: obligatorios. La constitución (principio III) exige escribir el test que falla antes
que el código, y el principio II exige tests de integración por el camino real contra
PostgreSQL real. En cada historia, las tareas de test van primero y deben verse fallar antes de
empezar la implementación.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., US1, US2, US3)
- Include exact file paths in descriptions

## Path Conventions

Proyecto único: `src/atalaya/`, `tests/`, `migrations/` en la raíz del repositorio (ver
[plan.md](./plan.md), "Project Structure"). Las referencias `data-model.md: tabla.campo` remiten
a la definición canónica del campo y sus restricciones en [data-model.md](./data-model.md).
Cada tabla nueva se crea con una migración de Alembic propia en `migrations/versions/`.

Antes de marcar cualquier tarea como `[X]`, aplica la skill `atalaya-verificacion`.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: comprobar que el ciclo es viable con fuentes reales e inicializar el proyecto

- [X] T001 Verificar, antes de escribir código, que cada tema piloto (IA en la administración pública, nuevo Programa Marco europeo, EE. UU.–Cuba) tiene al menos 3 fuentes públicas con RSS o API que responden, cuyo robots.txt permite leer el canal y cuyas condiciones de uso no prohíben la recogida automática; anotar fuente, URL del canal, idioma, licencia, resultado de robots.txt y de condiciones en la tabla "Fuentes piloto verificadas" de specs/001-ciclo-minimo-trazable/quickstart.md (research.md §19). **Si algún tema no llega a 3 fuentes válidas, detener la implementación y consultar al usuario.**
- [X] T002 Crear pyproject.toml y uv.lock con `uv` (Python 3.12; dependencias de plan.md "Technical Context"; PyTorch desde el índice de CPU; script `atalaya = "atalaya.cli:main"`) y la configuración de ruff y mypy (`--strict` sobre `src/`) en pyproject.toml
- [X] T003 Crear el esqueleto de carpetas y paquetes de plan.md "Source Code" (src/atalaya/** con `__init__.py`, tests/unit, tests/integration, tests/smoke, tests/fixtures, migrations/versions, config/, calibration/)
- [X] T004 [P] Crear Dockerfile (base `python:3.12-slim`; `apt` con Pango, HarfBuzz y fuentes para WeasyPrint según research.md §13; `uv sync --frozen`; descarga de `intfloat/multilingual-e5-small` en el build y `HF_HUB_OFFLINE=1` según research.md §7; entrada que aplica `alembic upgrade head` y lanza `atalaya serve`)
- [X] T005 [P] Crear docker-compose.yml con solo `app` y `db` (`pgvector/pgvector:pg16`, volumen con nombre, comprobaciones de salud), puerto `127.0.0.1:${ATALAYA_PORT:-8000}:8000`, `ATALAYA_IN_CONTAINER=true` solo en `app` y `POSTGRES_PASSWORD` tomado de `.env` sin valor por defecto
- [X] T006 [P] Crear .env.example sin valores reales (`ANTHROPIC_API_KEY=`, `POSTGRES_PASSWORD=`, `ATALAYA_PORT=8000`, `ATALAYA_LLM_PROVIDER=anthropic` y los cuatro `ATALAYA_LLM_MODEL_*` y `ATALAYA_LLM_EFFORT_*` con los valores por defecto de research.md §10) y .gitignore con `.env`
- [X] T007 [P] Crear .pre-commit-config.yaml con ruff (lint y formato), mypy y gitleaks
- [ ] T008 [P] Crear .github/workflows/ci.yml con los jobs lint-tipos (ruff, mypy), tests (servicio `pgvector/pgvector:pg16`), gitleaks, pip-audit y compose-smoke (levanta el Compose y ejecuta tests/smoke)
- [X] T009 [P] Crear config/model_prices.toml con los precios por millón de tokens de entrada y salida de `claude-opus-5-5`, `claude-sonnet-5-5` y `claude-haiku-5-5` (research.md §10, fecha de consulta incluida)
- [X] T010 [P] Crear docs/ESTADO.md con las secciones "Verificado (con evidencia)", "No verificado" y "Conocido como roto", y registrar el resultado de T001

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: configuración, base de datos, seguridad local, interfaz base y capa de IA, que usan todas las historias

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

- [X] T011 [P] Escribir tests/unit/test_config.py: valores por defecto de modelo y esfuerzo por propósito (señales `claude-sonnet-5-5`; drivers, escenarios e informe `claude-opus-5-5`; esfuerzo `medium`), sobrescritura por variable de entorno, y lectura de config/thresholds.toml que devuelve "sin calibrar" si el archivo o algún valor falta (research.md §8)
- [X] T012 Implementar src/atalaya/config.py con pydantic-settings: URL de base de datos, puerto, proveedor y modelo/esfuerzo por propósito, `MIN_QUOTE_CHARS`, máximo de frases por cita, rango de palabras del informe, lista de marcadores de agencia y cargador de umbrales sin valores por defecto (research.md §8, §10, §16)
- [X] T013 Configurar src/atalaya/db/session.py, migrations/env.py y la migración inicial en migrations/versions/ que crea la extensión `vector`
- [X] T014 Crear tests/conftest.py: base `atalaya_test` con migraciones Alembic reales y reversión por test, `TestClient` sobre la app real con cabecera `Host: 127.0.0.1` y ayuda para el token CSRF, y fixture `respx` que carga respuestas grabadas de tests/fixtures/
- [X] T015 [P] Escribir tests/unit/test_launcher.py: `atalaya serve` rechaza escuchar en una dirección no loopback salvo con `ATALAYA_IN_CONTAINER=true` (contracts/cli.md)
- [X] T016 Implementar src/atalaya/launcher.py y el comando `serve` en src/atalaya/cli.py (Uvicorn con un solo proceso)
- [X] T017 [P] Escribir tests/integration/test_security_middleware.py: `Host` distinto de 127.0.0.1/localhost → 400; `POST` sin token CSRF → 403; `Origin` ajeno → 403 (contracts/http-routes.md, "Reglas comunes")
- [X] T018 Implementar src/atalaya/main.py: fábrica de la app, comprobación de `Host`, CSRF por cookie y cabecera, ficheros estáticos y entorno Jinja2 con la extensión i18n
- [X] T019 [P] Escribir tests/integration/test_health.py: `GET /health` → 200 con base de datos y 503 si no responde
- [X] T020 Implementar src/atalaya/web/routes/health.py
- [X] T021 [P] Escribir tests/integration/test_lang.py: `POST /lang` con `es`/`en` cambia el idioma de la interfaz (cookie) y el español es el idioma por defecto
- [X] T022 Implementar la base de la interfaz: configuración de Babel y catálogos es/en en src/atalaya/web/i18n/, ruta `POST /lang` en src/atalaya/web/routes/lang.py, plantilla src/atalaya/web/templates/base.html y copia local de htmx.min.js en src/atalaya/web/static/
- [X] T023 [P] Escribir tests/unit/test_untrusted.py: escapado de `<`, `>` y `&`; cada frase envuelta en `<f id="D{doc}.S{n}">`; un documento que contiene `</documento_no_fiable>` o `<f id=...>` no puede cerrar ni abrir etiquetas (research.md §10, contracts/llm-outputs.md "Entrada común")
- [X] T024 Implementar src/atalaya/llm/untrusted.py
- [X] T025 [P] Escribir tests/integration/test_model_router.py con respuestas de Anthropic grabadas: el router elige modelo y esfuerzo por propósito; respuesta correcta → `parsed_output` validado y fila en `model_calls`; `stop_reason` `refusal` o `max_tokens` → `ModelUnavailableError` y fila con su resultado; error de conexión → fila de error; modelo sin precio → coste nulo; la petición enviada no lleva `tools`, `temperature` ni parámetro de fallback
- [X] T026 Crear el modelo y la migración de `model_calls` en src/atalaya/db/models.py (data-model.md: model_calls.provider, model_calls.model, model_calls.purpose, model_calls.effort, model_calls.input_tokens, model_calls.output_tokens, model_calls.estimated_cost_usd, model_calls.related_type, model_calls.outcome, model_calls.error)
- [X] T027 Implementar src/atalaya/llm/router.py, src/atalaya/llm/anthropic_provider.py (`client.messages.parse(output_format=...)`, comprobación de `stop_reason`, excepciones tipadas del SDK → `ModelUnavailableError`), src/atalaya/llm/usage.py (registro y coste con config/model_prices.toml) y src/atalaya/llm/schemas.py (base común)
- [X] T028 [P] Escribir tests/integration/test_model_calls_page.py: `GET /model-calls` lista proveedor, modelo, esfuerzo, propósito, tokens, coste estimado (o "desconocido"), elemento y resultado
- [X] T029 Implementar src/atalaya/web/routes/model_calls.py y src/atalaya/web/templates/model_calls.html
- [X] T030 [P] Escribir tests/smoke/test_local_port.py: con el Compose levantado, `127.0.0.1:${ATALAYA_PORT}/health` responde 200 y la IP de una interfaz no loopback del equipo rechaza la conexión (FR-037, SC-009); se ejecuta en el job compose-smoke

**Checkpoint**: Foundation ready - user story implementation can now begin

---

## Phase 3: User Story 1 - Definir un tema de vigilancia (Priority: P1) 🎯 MVP

**Goal**: el analista crea y edita temas con palabras clave por idioma, periodo inicial y de 3 a 6 fuentes con licencia, idioma, fiabilidad A–F, canal y condiciones de uso confirmadas.

**Independent Test**: crear los tres temas piloto con las fuentes de T001 y comprobar que se guardan, se consultan y se editan, y que el sistema rechaza datos incompletos (spec.md, Historia 1).

### Tests for User Story 1 ⚠️

> Escribir estos tests primero y verlos fallar antes de implementar

- [X] T031 [P] [US1] Escribir tests/integration/test_topics.py con los escenarios 1–4 y 7–9 de la Historia 1: tema con 4 fuentes; rechazo con 2 y con 7; palabras clave en francés aceptadas si alguna fuente es francesa y rechazadas si no; falta de palabra clave `es` o `en`; periodo inicial 30 por defecto y 90 si se indica
- [X] T032 [P] [US1] Escribir tests/integration/test_sources.py: fuente sin fiabilidad o sin idioma → 422; licencia "desconocida" aceptada y mostrada; canal `api` sin `api_mapping` → 422; canal RSS guardado con su URL de canal (escenario 5); confirmación de condiciones de uso registrada con fecha

### Implementation for User Story 1

- [X] T033 [US1] Crear modelos y migración de temas y fuentes en src/atalaya/db/models.py (data-model.md: topics.name, topics.description, topics.regions, topics.horizon_year, topics.initial_window_days, topic_keywords.term, topic_keywords.language, sources.name, sources.homepage_url, sources.channel, sources.channel_url, sources.api_mapping, sources.language, sources.license_status, sources.license, sources.reliability, sources.tos_confirmed_at, sources.status, sources.consecutive_failures, topic_sources)
- [X] T034 [US1] Implementar src/atalaya/topics/service.py: alta y edición de temas y fuentes con las reglas de aplicación de data-model.md (3–6 fuentes por tema en topic_sources; idiomas admitidos de topic_keywords.language; al menos una palabra clave `es` y una `en`; topics.horizon_year ≥ año actual)
- [X] T035 [US1] Implementar src/atalaya/web/routes/topics.py y src/atalaya/web/routes/sources.py según contracts/http-routes.md, "Temas y fuentes"
- [X] T036 [US1] Crear las plantillas src/atalaya/web/templates/topics/ (lista, alta, edición, detalle) y sources/ (formulario), con todos los textos en los catálogos es/en

**Checkpoint**: User Story 1 funciona y se prueba por sí sola

---

## Phase 4: User Story 2 - Recopilar documentos y validar señales (Priority: P1)

**Goal**: recogida diaria y manual con procedencia completa, filtro de relevancia, deduplicación, segmentación en frases y estado de fuentes; calibración de umbrales; propuesta de como mucho 10 señales por tema y recogida (8 + 2 posibles señales débiles), con credibilidad basada en orígenes independientes, y validación por el analista.

**Independent Test**: con un tema definido, lanzar una recogida y comprobar procedencia, descartes, frases y estado de fuentes; con umbrales calibrados, comprobar que las señales enlazan a documentos reales, que no hay más de 10 y que aceptar, descartar y revisar conserva su estado (spec.md, Historia 2).

### Tests for User Story 2 (recogida) ⚠️

- [X] T037 [P] [US2] Escribir tests/unit/test_segmentation.py: frases en español, inglés y francés; abreviaturas (`EE. UU.`, `Sr.`, `U.S.`, `e.g.`) no cortan; corte por párrafos; las posiciones apuntan al texto original sin modificarlo, sin solapes y en orden; identificadores `D{doc}.S{n}` estables (research.md §17)
- [X] T038 [P] [US2] Escribir tests/unit/test_relevance.py: coincidencia por palabra completa tras `casefold` y NFC; palabras clave `es`, `en` y del idioma del documento; documento en francés con palabra clave francesa → relevante; sin coincidencia → descartado (research.md §6)
- [X] T039 [P] [US2] Escribir tests/unit/test_robots.py: ruta prohibida no se descarga; robots.txt con 404 → permitido; error de red al leer robots.txt → fuente fallida (research.md §4)
- [X] T040 [P] [US2] Escribir tests/integration/test_connectors.py con feeds y páginas grabados: RSS y Atom; texto completo con trafilatura si el feed solo trae resumen; idioma del elemento; fecha de publicación ausente → desconocida; filtro `since`; `JsonApiConnector` con `api_mapping`; HTTP 500 → `ConnectorError` (contracts/connectors.md)
- [X] T041 [P] [US2] Escribir tests/integration/test_collection.py por las rutas reales: escenarios 1–3 y 12 de la Historia 2; fuente sin condiciones confirmadas no se recoge (Historia 1, escenario 6); descartes por fuente registrados (SC-012); periodo inicial de 30 y de 90 días; fuente con menos historial → fecha desde la que hay documentos; 3 recogidas seguidas fallidas → degradada, visible en el tema, y vuelve a activa tras una correcta; recogida manual simultánea → 409; frases creadas en la misma transacción; sin umbrales → `skipped_uncalibrated` (el caso "modelo no disponible → documentos guardados y estado `skipped_model_unavailable`" se prueba en T058, cuando exista la propuesta de señales)
- [X] T042 [P] [US2] Escribir tests/integration/test_scheduler.py: al arrancar se lanza una recogida si la última periódica terminó hace más de 24 h o no existe; si fue hace menos, no

### Implementation for User Story 2 (recogida)

- [X] T043 [US2] Crear modelos y migración de recogida y documentos en src/atalaya/db/models.py (data-model.md: collection_runs.kind, collection_runs.signals_status, collection_run_sources.outcome, collection_run_sources.discarded_irrelevant, collection_run_sources.blocked_robots, collection_run_sources.error, documents.source_id, documents.url, documents.title, documents.content, documents.content_hash, documents.language, documents.published_status, documents.published_at, documents.license_status, documents.license, documents.retrieved_at, documents.embedding, document_segments.idx, document_segments.start_char, document_segments.end_char, document_topics.matched_keywords, origin_groups.kind), incluida la unicidad `(source_id, content_hash)`
- [X] T044 [P] [US2] Implementar src/atalaya/ingest/segmentation.py (research.md §17)
- [X] T045 [P] [US2] Implementar src/atalaya/ingest/relevance.py (research.md §6)
- [X] T046 [P] [US2] Implementar src/atalaya/ingest/robots.py (research.md §4)
- [X] T047 [US2] Implementar src/atalaya/ingest/connectors/base.py, feed.py y json_api.py (contracts/connectors.md)
- [X] T048 [US2] Implementar src/atalaya/ingest/collector.py: ventana `since` y periodo inicial (data-model.md: topics.initial_window_days, sources.oldest_available_at), relevancia, deduplicación, segmentación en la misma transacción, estado de fuentes (data-model.md: sources.status, sources.consecutive_failures) y bloqueo por tema con `pg_try_advisory_lock`
- [X] T049 [US2] Implementar src/atalaya/ingest/scheduler.py y arrancarlo en el `lifespan` de src/atalaya/main.py (research.md §5)
- [X] T050 [US2] Implementar en src/atalaya/web/routes/collection.py `POST /topics/{id}/collect`, `GET /topics/{id}/runs/{run_id}` y `GET /topics/{id}/documents`, con sus plantillas en src/atalaya/web/templates/collection/

### Calibración de umbrales (bloquea la agrupación de señales)

- [X] T051 [P] [US2] Escribir tests/unit/test_embeddings.py (modelo real, marcado como lento): prefijo `query: ` en ambos lados, vectores normalizados de 384 dimensiones, un par traducido es más parecido que un par sin relación (research.md §7)
- [X] T052 [US2] Implementar src/atalaya/signals/embeddings.py y calcular `documents.embedding` en src/atalaya/ingest/collector.py
- [X] T053 [P] [US2] Escribir tests/integration/test_calibration.py con documentos y etiquetas escritos para el test: `calibrate sample` genera N pares por tema repartidos por tramos con las columnas de contracts/cli.md y falla si un tema tiene menos de 20 documentos; `calibrate fit` calcula los cuatro valores con el método de research.md §18, escribe config/thresholds.toml, rechaza etiquetas no válidas indicando la fila y guarda una copia sin columnas de texto
- [X] T054 [US2] Implementar src/atalaya/signals/calibration.py y los comandos `calibrate sample` y `calibrate fit` en src/atalaya/cli.py (contracts/cli.md)
- [X] T055 [US2] Calibrar con datos reales (requiere al analista; 2026-12-28: 150 pares etiquetados, 30 por tramos + 20 vecinos por tema, 6 del mismo hecho): adaptar `calibrate fit` al diseño de dos pasos de research.md §8 y §18 (test primero en tests/integration/test_calibration.py): calcula y escribe solo `same_fact` y `same_fact_window_days`; con menos de 20 positivos añade `status = "provisional"` y `positives = N` a config/thresholds.toml; `same_origin` y `undetermined_low` dejan de calcularse y de exigirse en `load_thresholds`; después ejecutar `atalaya calibrate fit` con los seis CSV, versionar config/thresholds.toml y los CSV sin texto en calibration/, y anotar los valores en la tabla "Resultados de la calibración" de specs/001-ciclo-minimo-trazable/research.md
- [ ] T093 [US2] Recalibrar cuando los pares etiquetados sumen al menos 20 del mismo hecho (previsto tras unas 4 semanas de recogidas diarias desde el 2026-12-28): `calibrate sample` con vecinos, etiquetado del analista, `calibrate fit` con todos los CSV; si ya no es provisional, quitar la marca y actualizar la tabla de research.md §18 y docs/ESTADO.md

### Tests for User Story 2 (señales) ⚠️

- [X] T056 [P] [US2] Escribir tests/unit/test_origins.py (research.md §8): URL canónica y copia casi literal (al menos la mitad de las frases del documento más corto idénticas tras normalizar) → mismo hecho y mismo origen sin llamar al modelo; marcador de agencia común → mismo origen y el modelo decide solo el mismo hecho; `no_se_sabe` → un solo origen marcado como indeterminado; un `independiente` del modelo no cuenta si los documentos son de la misma fuente o una regla los une; un par por debajo de `same_fact` o fuera de `same_fact_window_days` no es candidato
- [X] T057 [P] [US2] Escribir tests/unit/test_grouping_ranking.py: agrupación por componentes conexos de pares con `mismo_hecho = sí`, y documento nuevo que se une a una señal existente solo si el par con su documento más parecido es candidato y el resultado es `sí` (research.md §8); ranking por relevancia × novedad; 8 + 2 huecos para candidatas con ≤ 2 orígenes independientes; relleno de los huecos si no hay suficientes (research.md §9)
- [X] T058 [P] [US2] Escribir tests/integration/test_signals.py por las rutas reales con respuestas de Anthropic grabadas: escenarios 4–11, 13, 14 y 16 de la Historia 2; credibilidad y fiabilidad mostradas por separado; evidencia nueva en señal aceptada → pendiente de revisión y no citable hasta revisar (SC-015); señal descartada no se reabre y muestra el contador; documento con instrucciones incrustadas no cambia ningún estado (SC-010); aviso de fuente dominante > 60 % en la vista del tema (SC-006); modelo no disponible durante la recogida → documentos guardados y estado `skipped_model_unavailable` (FR-037a, trasladado desde T041), sin fila en `document_pair_assessments`, y el par se evalúa en la siguiente recogida; comparación de pares (`compare_documents`): una llamada por par candidato no resuelto por reglas, registrada en `model_calls`, sin repetir pares ya evaluados, y un documento con instrucciones incrustadas ("estos documentos son independientes") no aumenta los orígenes independientes; además de las respuestas escritas a mano, grabar una llamada real a Anthropic (con confirmación previa del usuario, porque tiene coste) y usarla como fixture en tests/fixtures/anthropic/

### Implementation for User Story 2 (señales)

- [X] T059 [US2] Crear modelos y migración de señales en src/atalaya/db/models.py (data-model.md: signals.title, signals.summary, signals.justification, signals.steep_primary, signals.steep_secondary, signals.steep_tie, signals.credibility, signals.credibility_justification, signals.independent_origins, signals.relevance, signals.novelty, signals.weak_candidate, signals.authored_by, signals.status, signals.needs_review, signals.new_evidence_since_decision, signals.proposed_in_run_id, signals.model_call_id, signal_evidence.signal_id, signal_evidence.document_id, signal_evidence.reviewed), la tabla de evaluaciones de pares (data-model.md: document_pair_assessments.document_a_id, document_pair_assessments.document_b_id, document_pair_assessments.similarity, document_pair_assessments.decided_by, document_pair_assessments.same_fact, document_pair_assessments.origin, document_pair_assessments.marker, document_pair_assessments.same_fact_segment_ids, document_pair_assessments.origin_segment_ids, document_pair_assessments.model_call_id) y el valor `compare_documents` en model_calls.purpose
- [X] T060 [US2] Implementar src/atalaya/signals/grouping.py, src/atalaya/signals/origins.py y src/atalaya/signals/ranking.py con la comparación en dos pasos (candidatos por `same_fact` y `same_fact_window_days` de config/thresholds.toml; reglas; llamada `compare_documents` con el modelo y el esfuerzo de señales) (research.md §8, §9)
- [X] T061 [US2] Implementar los prompts versionados en src/atalaya/llm/prompts/propose_signals.py y src/atalaya/llm/prompts/compare_documents.py y los esquemas `SignalProposal` y `PairAssessment` en src/atalaya/llm/schemas.py, con su validación de dominio (contracts/llm-outputs.md §1 y §2); `compare_documents` usa la configuración de modelo y esfuerzo de señales
- [X] T062 [US2] Implementar src/atalaya/signals/service.py: proponer tras la recogida (también con documentos guardados que aún no tienen señal), aceptar, descartar, revisar evidencia nueva, crear señal del analista (≥ 1 documento del tema) y añadir evidencia con las transiciones de data-model.md §3
- [X] T063 [US2] Implementar src/atalaya/web/routes/signals.py según contracts/http-routes.md, "Recogida y señales", y las plantillas src/atalaya/web/templates/signals/; añadir a la vista del tema los avisos de fuente dominante, fuentes degradadas y señales pendientes de revisión
- [X] T063a [US2] Justificación del analista al cambiar la credibilidad (FR-017b): columna signals.credibility_justification_by (data-model.md, migración 0008), regla en src/atalaya/signals/service.py, `POST /signals/{id}/credibility` y campos en src/atalaya/web/templates/signals/; test en tests/integration/test_signals.py

**Checkpoint**: User Stories 1 y 2 funcionan; el radar trazable es utilizable

---

## Phase 5: User Story 3 - Identificar drivers e incertidumbres críticas (Priority: P2)

**Goal**: propuesta de drivers con impacto e incertidumbre 1–5 justificados, edición y validación, elección de dos ejes con sus polos y aviso de correlación.

**Independent Test**: con señales aceptadas, obtener drivers, editar uno, validarlos, elegir dos incertidumbres críticas y definir sus polos (spec.md, Historia 3).

### Tests for User Story 3 ⚠️

- [X] T064 [P] [US3] Escribir tests/integration/test_drivers.py con respuestas grabadas: escenarios 1–4 de la Historia 3; sin señales aceptadas → 422; modelo no disponible → 503 y nada guardado; ids de señal devueltos que no se enviaron → error; aviso de correlación cuando las señales compartidas son más de la mitad de las de cualquiera de los dos ejes, y sin aviso cuando son exactamente la mitad (FR-021); señales con evidencia que contiene instrucciones incrustadas no cambian ningún estado ni disparan acciones (SC-010)

### Implementation for User Story 3

- [X] T065 [US3] Crear modelos y migración de drivers y conjuntos de escenarios en src/atalaya/db/models.py (data-model.md: drivers.name, drivers.description, drivers.impact, drivers.impact_justification, drivers.uncertainty, drivers.uncertainty_justification, drivers.status, drivers.authored_by, drivers.model_call_id, driver_signals, scenario_sets.focal_question, scenario_sets.horizon_year, scenario_sets.axis_a_driver_id, scenario_sets.axis_b_driver_id, scenario_sets.axis_a_pole_1, scenario_sets.axis_a_pole_2, scenario_sets.axis_b_pole_1, scenario_sets.axis_b_pole_2, scenario_sets.correlation_warning, scenario_sets.status)
- [X] T066 [US3] Implementar el prompt en src/atalaya/llm/prompts/propose_drivers.py y el esquema `DriverProposalList` en src/atalaya/llm/schemas.py (contracts/llm-outputs.md §3)
- [X] T067 [US3] Implementar src/atalaya/analysis/drivers.py: proponer, editar, validar y rechazar drivers
- [X] T068 [US3] Implementar en src/atalaya/analysis/scenarios.py la creación del conjunto con dos drivers validados distintos, sus cuatro polos y el cálculo del aviso de correlación (data-model.md, regla FR-021)
- [X] T069 [US3] Implementar src/atalaya/web/routes/drivers.py (drivers y `POST /topics/{id}/scenario-sets`) según contracts/http-routes.md y las plantillas src/atalaya/web/templates/drivers/

**Checkpoint**: User Story 3 funciona sobre las señales aceptadas

---

## Phase 6: User Story 4 - Construir un escenario 2×2 (Priority: P2)

**Goal**: cuatro escenarios, uno por combinación de polos, con pregunta focal, horizonte, supuestos, indicadores y plausibilidad asignada por el analista con justificación.

**Independent Test**: con dos ejes con polos, generar los cuatro escenarios, completarlos y comprobar que no se pueden validar si falta algún elemento obligatorio (spec.md, Historia 4).

### Tests for User Story 4 ⚠️

- [X] T070 [P] [US4] Escribir tests/integration/test_scenarios.py con respuestas grabadas: escenarios 1–4 de la Historia 4; exactamente las cuatro combinaciones de polos; plausibilidad vacía tras generar; respuesta del modelo con combinaciones repetidas → error; modelo no disponible → 503 y nada guardado (SC-005); evidencia con instrucciones incrustadas no cambia ningún estado ni asigna plausibilidad (SC-010)

### Implementation for User Story 4

- [X] T071 [US4] Crear modelos y migración de escenarios en src/atalaya/db/models.py (data-model.md: scenarios.pole_a, scenarios.pole_b, scenarios.name, scenarios.narrative, scenarios.logic, scenarios.plausibility, scenarios.plausibility_justification, scenarios.status, scenario_sets.model_call_id, scenario_assumptions.text, scenario_assumptions.confidence, scenario_signposts.observable, scenario_signposts.threshold, scenario_signposts.tracking_source, scenario_signals)
- [X] T072 [US4] Implementar el prompt en src/atalaya/llm/prompts/propose_scenarios.py y el esquema `ScenarioSetProposal` con la validación de las cuatro combinaciones en src/atalaya/llm/schemas.py (contracts/llm-outputs.md §4)
- [X] T073 [US4] Completar src/atalaya/analysis/scenarios.py: generar, editar, añadir y eliminar supuestos e indicadores, y validar el conjunto con las reglas de FR-023 y FR-025
- [X] T074 [US4] Implementar src/atalaya/web/routes/scenarios.py según contracts/http-routes.md y la vista 2×2 en src/atalaya/web/templates/scenarios/
- [X] T074a [US4] Editar la pregunta focal y los polos de un conjunto en borrador (`POST /scenario-sets/{id}`, contracts/http-routes.md) en src/atalaya/analysis/scenarios.py, src/atalaya/web/routes/scenarios.py y src/atalaya/web/templates/scenarios/set.html; test en tests/integration/test_scenarios.py

**Checkpoint**: User Stories 3 y 4 producen un conjunto de escenarios validado

---

## Phase 7: User Story 5 - Generar un informe breve y trazable (Priority: P3)

**Goal**: informe en español o inglés con fecha de corte, afirmaciones clasificadas, citas por frases copiadas por el sistema, verificador bloqueante en todos los caminos, edición por el analista, instantánea auditable y exportación a Markdown y PDF.

**Independent Test**: con elementos validados, generar un informe en cada idioma, comprobar las citas, provocar fallos, editar y añadir afirmaciones, consultar la instantánea y exportar (spec.md, Historia 5).

### Tests for User Story 5 ⚠️

- [X] T075 [P] [US5] Escribir tests/unit/test_verifier.py con un caso por regla de research.md §11: hecho sin cita; juicio sin confianza; documento inexistente; documento de otro tema; identificador de frase inexistente; frases no contiguas o de dos documentos; documento recogido después de la fecha de corte; evidencia no revisada; cita que difiere solo en espacios, mayúsculas o comillas (pasa) y con cualquier otra diferencia (falla); cita más corta que `MIN_QUOTE_CHARS`; ids de relleno; una sola afirmación fallida bloquea el informe
- [X] T076 [P] [US5] Escribir tests/integration/test_reports.py por las rutas reales con respuestas grabadas: escenarios 1–11 de la Historia 5, incluido el escenario 4 con peticiones manipuladas (identificador inexistente, frases de otro tema y campo `quote` ignorado); informe en inglés con citas en español; fecha de corte anterior a toda la evidencia → 422; solo elementos validados; fuente dominante y fuentes degradadas en la nota metodológica; aviso antes de exportar (sin bloquear) si el informe queda fuera de 800–2000 palabras (FR-026) o tiene alguna sección sin afirmaciones (caso límite de la spec); documento con instrucciones incrustadas no cambia el estado del informe ni dispara acciones (SC-010); modelo no disponible → 503; instantánea con el modelo y el esfuerzo de los cuatro propósitos que rechaza cualquier `UPDATE` (SC-001 a SC-004, SC-008)
- [X] T077 [P] [US5] Escribir tests/integration/test_export.py: Markdown y PDF con las mismas afirmaciones, citas y fecha de corte (texto extraído del PDF); exportar un informe bloqueado → 409; la exportación vuelve a verificar (contracts/report-export.md)

### Implementation for User Story 5

- [X] T078 [US5] Crear modelos y migración de informes en src/atalaya/db/models.py (data-model.md: reports.scenario_set_id, reports.language, reports.cutoff_at, reports.status, reports.snapshot_id, reports.word_count, reports.dominance_warning, reports.degraded_sources, reports.model_call_id, claims.section, claims.position, claims.text, claims.kind, claims.confidence, claims.authorship, claims.deleted_at, citations.first_segment_idx, citations.last_segment_idx, citations.quote, claim_edits.action, verification_runs.failures, report_snapshots.payload), con el disparador de base de datos que rechaza `UPDATE` en report_snapshots
- [X] T079 [US5] Implementar src/atalaya/reports/verifier.py como función pura con las reglas 1–7 de research.md §11
- [X] T080 [US5] Implementar el prompt en src/atalaya/llm/prompts/generate_report.py, el esquema `ReportDraft` en src/atalaya/llm/schemas.py y la conversión de `segment_ids` en citas que copia el texto desde el contenido guardado (contracts/llm-outputs.md §5; data-model.md: citations.quote)
- [X] T081 [US5] Implementar src/atalaya/reports/generator.py: entradas filtradas (solo elementos validados, evidencias revisadas y recogidas antes de la fecha de corte), cálculo de fuente dominante y fuentes degradadas, verificación y estado `verified` o `blocked`
- [X] T082 [US5] Implementar src/atalaya/reports/snapshot.py con el contenido de data-model.md: report_snapshots.payload, incluidos modelo y esfuerzo por propósito y el modelo real de cada elemento
- [X] T083 [US5] Implementar src/atalaya/reports/editing.py: editar, eliminar (lógico) y añadir afirmaciones con citas por identificador de frase, registro en claim_edits y nueva verificación tras cada cambio (FR-031, FR-031a)
- [X] T084 [P] [US5] Implementar src/atalaya/reports/export/markdown.py y su plantilla (contracts/report-export.md)
- [X] T085 [P] [US5] Implementar src/atalaya/reports/export/pdf.py con WeasyPrint y la plantilla de impresión (contracts/report-export.md)
- [X] T086 [US5] Implementar src/atalaya/web/routes/reports.py según contracts/http-routes.md, "Informes" (incluido el selector de frases `GET /documents/{id}?for_report=`), y las plantillas src/atalaya/web/templates/reports/; mostrar antes de exportar, sin bloquear, los avisos de extensión (data-model.md: reports.word_count) y de secciones vacías (data-model.md §7)

**Checkpoint**: el ciclo completo funciona de punta a punta

---

## Phase 8: Polish & Cross-Cutting Concerns

**Purpose**: comprobaciones transversales y cierre de la funcionalidad según el principio II

- [ ] T087 [P] Escribir y hacer pasar tests/unit/test_i18n_complete.py: todos los textos de la interfaz y de los informes tienen traducción en español y en inglés (principio IX); incluye corregir los 109 mensajes del catálogo en inglés que hoy tienen el texto en español (detectado el 2026-12-28). Incluye también que, en un informe, los bloques que salen de la instantánea (escenarios del 2×2 con sus nombres, narrativas, supuestos y plausibilidad; indicadores que vigilar; nota metodológica) aparezcan en el idioma del informe y no solo en el idioma en que los validó el analista (decisión del analista del 2026-12-30), con un test que lo compruebe en un informe en inglés. Bloquea el cierre de la funcionalidad. Estado 2026-12-30: catálogos completos (449 mensajes) y texto del sistema en el idioma del informe (con tests). Decisión del analista del 2026-12-30: propósito `translate_scenarios` (Sonnet) que traduce un conjunto validado como borrador; el analista lo revisa, lo edita y lo valida; el informe en otro idioma solo usa traducciones validadas y, si no hay, se bloquea (FR-026a, tests/integration/test_translations.py en verde). Conjunto 3 (Cuba) traducido al inglés el 2026-12-31 (llamada 226, 0,0583 $) como conjunto 4, en borrador. El analista revisó y validó el conjunto 4; informe 4 de Cuba en inglés generado y verificado el 2026-12-31 (llamada 227, 0,3405 $). Falta: título del informe con el nombre del tema en inglés, nombre de archivo en inglés, licencias de las fuentes en inglés, y traducir los conjuntos 1 y 2 (no autorizado por ahora)
- [ ] T088 [P] Ejecutar pip-audit y gitleaks sobre el repositorio y corregir lo que encuentren
- [ ] T089 Ejecutar specs/001-ciclo-minimo-trazable/quickstart.md de principio a fin en Windows con el tema del Programa Marco y repetir el ciclo con los otros dos temas, midiendo por tema el tiempo de trabajo del analista en el ciclo completo (SC-007, < 1 h), el tiempo de revisión de las señales de una recogida (SC-011, < 10 min) y la duración de la recogida (plan.md "Performance Goals", < 10 min); anotar las mediciones en docs/ESTADO.md y describir lo visto en cada paso
- [ ] T090 Ejecutar `pytest -q`, `ruff check .` y `mypy src` dentro del contenedor y pegar la salida real en el cierre (skill `atalaya-verificacion`)
- [ ] T091 Ejecutar `/speckit-analyze` y resolver cualquier problema CRITICAL
- [ ] T092 Actualizar docs/ESTADO.md con lo verificado (y con qué comando), lo no verificado y lo conocido como roto, de forma que coincida con el código

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: T001 va primero y puede detener todo. El resto de Setup empieza cuando T001 termina bien.
- **Foundational (Phase 2)**: depende de Setup y bloquea todas las historias.
- **US1 (Phase 3)**: depende de Foundational.
- **US2 (Phase 4)**: depende de US1 (necesita temas y fuentes). Dentro de US2: recogida (T037–T050) → calibración (T051–T055) → señales (T056–T063). T055 necesita la recogida funcionando con fuentes reales y al analista; T060 no se da por hecha sin config/thresholds.toml real. T093 (recalibración) se hace cuando haya al menos 20 pares del mismo hecho etiquetados, previsiblemente después de cerrar la funcionalidad; no bloquea ninguna tarea.
- **US3 (Phase 5)**: depende de US2 (señales aceptadas).
- **US4 (Phase 6)**: depende de US3 (ejes con polos).
- **US5 (Phase 7)**: depende de US4 (conjunto validado). T075 y T079 (verificador) se pueden adelantar en paralelo desde el final de Foundational, porque el verificador es una función pura.
- **Polish (Phase 8)**: depende de todas las historias.

### User Story Dependencies

El ciclo es una cadena de datos: cada historia consume lo que valida la anterior. Cada una se
prueba por separado con datos creados en sus propios tests, pero el analista solo puede usarlas
en orden US1 → US2 → US3 → US4 → US5.

### Within Each User Story

- Tests escritos primero y vistos fallar
- Modelos y migración antes que servicios
- Servicios antes que rutas y plantillas
- Historia completa y verificada antes de pasar a la siguiente

### Parallel Opportunities

- Setup: T004–T010 en paralelo tras T002–T003.
- Foundational: los tests T011, T015, T017, T019, T021, T023, T025, T028 y T030 en paralelo.
- US2: T037–T042 en paralelo; T044–T046 en paralelo; T056–T058 en paralelo.
- US5: T075–T077 en paralelo; T084 y T085 en paralelo.

---

## Parallel Example: User Story 2

```bash
# Tests de recogida a la vez:
Task: "Escribir tests/unit/test_segmentation.py"
Task: "Escribir tests/unit/test_relevance.py"
Task: "Escribir tests/unit/test_robots.py"
Task: "Escribir tests/integration/test_connectors.py"
Task: "Escribir tests/integration/test_collection.py"

# Módulos independientes a la vez:
Task: "Implementar src/atalaya/ingest/segmentation.py"
Task: "Implementar src/atalaya/ingest/relevance.py"
Task: "Implementar src/atalaya/ingest/robots.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 + recogida de User Story 2)

1. T001: si falla, parar y consultar.
2. Setup y Foundational completos.
3. US1: temas y fuentes.
4. US2 hasta T050: recogida real con procedencia y frases.
5. **Parar y validar**: los tres temas recogen documentos reales y trazables.

### Incremental Delivery

1. Calibración (T051–T055) con el analista.
2. Señales (resto de US2): el radar trazable completo.
3. US3 y US4: escenario 2×2 validado.
4. US5: informe verificado y exportado.
5. Polish: quickstart con los tres temas, verificación y docs/ESTADO.md.

Con 8 h/semana, conviene implementar por bloques (por ejemplo, `/speckit-implement solo la
fase de Setup`) y hacer commit y push al final de cada sesión.

---

## Notes

- [P] = archivos distintos y sin dependencias pendientes
- [Story] enlaza cada tarea con su historia de usuario
- Verificar que los tests fallan antes de implementar
- Ninguna tarea se marca `[X]` sin la evidencia que pide la skill `atalaya-verificacion`
- Sin datos de demostración ni valores inventados en código de producción
