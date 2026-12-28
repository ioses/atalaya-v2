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

## No verificado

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

- Tras calibrar los umbrales (T055), la recogida guarda los documentos pero no propone señales
  hasta T060–T062: queda registrado en `collection_runs.signals_error`.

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
