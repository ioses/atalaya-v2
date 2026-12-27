# Estado del proyecto Atalaya

Documento único de estado (constitución, principio X). Debe coincidir con el código: si dice
algo que no se puede demostrar, es un defecto. Cada entrada indica con qué se verificó.

Última actualización: 2026-12-20 · Funcionalidad en curso: 001 (ciclo mínimo trazable),
rama `001-ciclo-minimo-trazable`. Hechas: Preparación (T001–T010), Base común (T011–T030) e
Historia 1, temas y fuentes (T031–T036).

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

## No verificado

- **CI** (T008): el flujo de GitHub Actions no se ha ejecutado todavía (no se ha hecho push).
- **Imagen base**: el editor avisa de 2 vulnerabilidades críticas y 1 alta en `python:3.12-slim`;
  sin revisar.
- **Respuestas de Anthropic en los tests**: `tests/fixtures/anthropic/` contiene respuestas
  escritas a mano con la forma de la API, no grabadas de llamadas reales.
- **Logs de migración**: `migrations/env.py` no carga la configuración de logging, así que
  `alembic upgrade head` no deja traza en los logs del contenedor (la migración sí se aplica).

## Conocido como roto

- Ninguno registrado.

## Notas de entorno

- En el equipo del analista, el puerto 8000 lo usa otro proyecto (`cuadernos-aventura`); para
  Atalaya hay que fijar `ATALAYA_PORT` (por ejemplo 8765) en `.env`.
- `uv` necesita `--system-certs` (o `UV_SYSTEM_CERTS=1`) en este equipo porque algo inspecciona
  el tráfico TLS.

## Decisiones pendientes de revisar

- Fuentes con licencia "desconocida" (EARTO, Granma, CiberCuba): uso local y privado; solo citas
  breves con enlace; revisar en la funcionalidad 002.
- EUA permite solo uso no comercial: revisar si Atalaya pasa a uso comercial.
