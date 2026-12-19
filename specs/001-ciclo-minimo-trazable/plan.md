# Implementation Plan: Ciclo mínimo de prospectiva trazable

**Branch**: `001-ciclo-minimo-trazable` | **Date**: 2026-12-19 | **Spec**: [spec.md](./spec.md)

**Note**: This template is filled in by the `/speckit-plan` command; its definition describes the execution workflow.

## Summary

Atalaya 001 permite a un único analista, en su propio ordenador, recorrer el ciclo tema →
recogida → señales → drivers → escenario 2×2 → informe, con la regla de oro verificada
automáticamente: ninguna afirmación factual sale en un informe sin una cita literal que existe
en un documento guardado del tema, recogido antes de la fecha de corte.

Enfoque técnico: una aplicación web monolítica en Python 3.12 (FastAPI + Jinja2/HTMX) con una
sola base de datos PostgreSQL 16 + pgvector, dos servicios en Docker Compose (app y db) y el
puerto publicado solo en 127.0.0.1. La recogida corre en un planificador dentro de la app.
Cada documento se segmenta en frases con identificador estable al guardarse. La agrupación de
documentos y la detección de copias usan embeddings multilingües locales más reglas
explícitas, con umbrales calibrados sobre pares etiquetados por el analista. El modelo de IA
(solo Claude API en esta funcionalidad, con modelo y esfuerzo configurables por propósito)
devuelve siempre salidas estructuradas validadas con Pydantic, nunca tiene herramientas y cita
solo identificadores de frase: el texto literal lo copia el sistema. Un único verificador
protege todos los caminos que generan, editan o exportan informes. Detalle de decisiones en
[research.md](./research.md).

## Technical Context

**Language/Version**: Python 3.12

**Primary Dependencies**: FastAPI, Uvicorn, Pydantic v2 + pydantic-settings, SQLAlchemy 2,
Alembic, psycopg 3, pgvector (Python), httpx, feedparser, trafilatura, APScheduler 3, anthropic
(SDK oficial), sentence-transformers + PyTorch CPU (modelo `intfloat/multilingual-e5-small`),
Jinja2, Babel, WeasyPrint. Desarrollo: pytest, respx, ruff, mypy, pre-commit, gitleaks,
pip-audit. Gestión con `uv`.

**Storage**: PostgreSQL 16 con extensión pgvector (imagen `pgvector/pgvector:pg16`), volumen
Docker con nombre. El contenido original de cada documento y su SHA-256 se guardan en la base
de datos.

**Testing**: pytest; integración contra el PostgreSQL real del Compose (base `atalaya_test`
con migraciones reales); fronteras externas (fuentes y API de Anthropic) simuladas con `respx`
y respuestas grabadas; rutas probadas con el `TestClient` sobre la app real; test de
comportamiento del puerto local en CI.

**Target Platform**: Docker Desktop en Windows 11 (WSL 2) para el analista; Linux en CI.
Sin despliegue en servidor (funcionalidad 002).

**Project Type**: aplicación web renderizada en servidor (un solo proyecto).

**Performance Goals**: interacciones de la interfaz en menos de 1 s salvo las que llaman al
modelo; recogida de un tema (≤ 6 fuentes, periodo inicial 30 días) en menos de 10 minutos en un
portátil; ciclo completo de un tema en menos de 1 hora de trabajo del analista (SC-007).

**Constraints**: solo 127.0.0.1 (FR-037); sin secretos en el repositorio; ninguna dependencia
de servicios externos salvo las fuentes y la API de Anthropic; sin fallback automático de
modelo; embeddings sin red en ejecución; imagen de la app que funcione sin GPU.

**Scale/Scope**: 1 usuario, 3 temas piloto, 3–6 fuentes por tema, del orden de cientos a pocos
miles de documentos por tema y año, ≤ 10 señales propuestas por tema y recogida.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

Constitución v1.0.0. Resultado inicial: **PASA** (sin violaciones). Re-comprobación tras la
fase 1: **PASA** (ver última columna).

| Principio | Cómo lo cumple el plan | Tras diseño |
|---|---|---|
| I. Trazabilidad verificable | Citas por fragmento ([research §17](./research.md)): el modelo y el analista solo eligen identificadores de frase y el sistema copia el texto literal del contenido guardado. Un solo verificador ([research §11](./research.md)) comprueba existencia del documento y de las frases, pertenencia al tema, fecha de corte, evidencia revisada y cita literal en el idioma original, más reglas anti-relleno. Lo llaman generar, editar, eliminar, añadir y exportar. Procedencia obligatoria en `documents` con estados explícitos para "desconocida" ([data-model](./data-model.md)). Fecha de corte en cada informe. | PASA |
| II. "Hecho" = punta a punta | Tests de integración por las rutas HTTP reales contra PostgreSQL real; solo se simulan fuentes y API de Anthropic en su frontera. Sin datos de demostración: el quickstart usa fuentes reales, verificadas en la primera tarea. Sin constantes inventadas: los umbrales de similitud no tienen valor por defecto y salen de la calibración; sin ellos no se proponen señales. El cierre sigue la skill `atalaya-verificacion`. | PASA |
| III. Test primero | `tasks.md` ordenará test antes que código. El test del puerto local ejecuta una conexión real, no lee archivos de configuración. | PASA |
| IV. Simplicidad | Dos servicios (app y db). Sin Redis, Celery, Neo4j, OpenSearch ni MinIO. Ollama no se añade (funcionalidad 007). Cada dependencia nueva está justificada en [research.md](./research.md) (§3 trafilatura, §5 APScheduler, §7 sentence-transformers/PyTorch CPU, §12 Babel, §13 WeasyPrint). | PASA |
| V. Seguridad por defecto | `.env` ignorado y `.env.example` sin valores; gitleaks en pre-commit y CI; pip-audit en CI; sin credenciales por defecto (PostgreSQL toma su contraseña de `.env`, sin valor por defecto en el Compose). Sin autenticación todavía → solo 127.0.0.1, con test (FR-037). Además: comprobación de `Host` y CSRF contra páginas maliciosas en el mismo navegador. Contenido externo delimitado como `<documento_no_fiable>` y el modelo sin herramientas: no puede disparar acciones. | PASA |
| VI. Soberanía y routing | Todo el contenido de esta funcionalidad es público (las fuentes son públicas), así que puede ir a la API externa. Routing explícito por configuración y por propósito (`ATALAYA_LLM_MODEL_<PROPÓSITO>`: Sonnet 5.5 para señales, Opus 5.5 para drivers, escenarios e informe). Cada llamada se registra en `model_calls` con proveedor, modelo, esfuerzo, propósito, tokens, coste y elemento, sin contenido; la instantánea guarda el modelo de cada propósito. Embeddings locales. La nota metodológica declara la asistencia de IA y la validación humana (AI Act). Hosting EEE: no aplica (solo local). | PASA |
| VII. Rigor prospectivo | Pregunta focal, horizonte, ≥ 1 supuesto y ≥ 1 indicador obligatorios. La plausibilidad no existe en el esquema del modelo: la asigna siempre el analista con justificación. Hecho/tendencia/juicio en datos y presentación. Solo lo validado entra en informes. Empate STEEP → revisión del analista, sin dimensión forzada. | PASA |
| VIII. Fuentes | Licencia, fiabilidad A–F e idioma por fuente; credibilidad 1–6 por señal, por separado. Respeto de robots.txt y condiciones de uso confirmadas. Aviso de fuente dominante (> 60 %) en el tema y en la nota metodológica. | PASA |
| IX. Bilingüe | Interfaz con gettext ES/EN; informes en español o inglés; fuentes en cualquier idioma (palabras clave por idioma, embeddings multilingües). | PASA |
| X. Una sola verdad documental | `docs/ESTADO.md` como documento único de estado; se actualiza al cerrar cada bloque con evidencia. Resuelve `TODO(STATE_DOC)`; falta enmendar la constitución (PATCH) con `/speckit-constitution`. | PASA, con la enmienda pendiente |

Notas:

- El usuario citó el requisito de "solo local" como FR-028; en la versión actual de la spec es
  **FR-037**. El plan usa FR-037.
- La guía de la API recomienda activar por defecto el fallback de modelo del servidor ante
  rechazos. **No se activa**, porque el usuario decidió "sin fallback automático" (FR-037a) y
  un cambio de modelo rompería la fidelidad de la instantánea.

## Project Structure

### Documentation (this feature)

```text
specs/001-ciclo-minimo-trazable/
├── spec.md
├── plan.md              # Este archivo
├── research.md          # Fase 0
├── data-model.md        # Fase 1
├── quickstart.md        # Fase 1
├── contracts/           # Fase 1
│   ├── http-routes.md
│   ├── cli.md
│   ├── llm-outputs.md
│   ├── connectors.md
│   └── report-export.md
├── checklists/
│   └── requirements.md
└── tasks.md             # Fase 2 (/speckit-tasks; no lo crea este comando)
```

### Source Code (repository root)

```text
pyproject.toml
uv.lock
Dockerfile
docker-compose.yml          # app + db; puerto "127.0.0.1:${ATALAYA_PORT}:8000"
.env.example
.pre-commit-config.yaml
.gitignore                  # incluye .env
config/
├── model_prices.toml       # precios por modelo para el coste estimado
└── thresholds.toml         # lo genera la calibración; no existe hasta entonces
calibration/                # pares etiquetados (ids, URL, hashes y etiquetas; sin texto)
docs/
└── ESTADO.md               # documento único de estado del proyecto
migrations/                 # Alembic
├── env.py
└── versions/
src/atalaya/
├── main.py                 # app FastAPI, lifespan (planificador), middleware Host/CSRF
├── launcher.py             # arranque de uvicorn; rechaza hosts no loopback fuera del contenedor
├── config.py               # pydantic-settings; umbrales y opciones
├── db/
│   ├── models.py           # SQLAlchemy 2 (data-model.md)
│   └── session.py
├── topics/                 # temas, palabras clave, fuentes (Historia 1)
├── ingest/
│   ├── connectors/         # base.py, feed.py, json_api.py
│   ├── robots.py
│   ├── relevance.py
│   ├── segmentation.py     # frases con identificador estable D{doc}.S{n}
│   ├── collector.py        # recogida, dedup, segmentación, estado de fuentes, periodo inicial
│   └── scheduler.py        # APScheduler
├── signals/
│   ├── embeddings.py       # multilingual-e5-small
│   ├── grouping.py         # mismo hecho
│   ├── origins.py          # mismo origen / indeterminado
│   ├── ranking.py          # 8 + 2 huecos
│   ├── calibration.py      # muestreo de pares y ajuste de umbrales
│   └── service.py          # proponer, aceptar, descartar, revisar, crear
├── cli.py                  # atalaya serve | calibrate sample | calibrate fit
├── analysis/
│   ├── drivers.py
│   └── scenarios.py        # 2×2, polos, correlación
├── llm/
│   ├── router.py           # ModelRouter
│   ├── anthropic_provider.py
│   ├── schemas.py          # contratos llm-outputs.md
│   ├── prompts/            # prompts versionados
│   ├── untrusted.py        # delimitado y escapado de contenido externo
│   └── usage.py            # registro y coste
├── reports/
│   ├── generator.py
│   ├── verifier.py         # verificador único
│   ├── editing.py          # editar, eliminar, añadir
│   ├── snapshot.py
│   └── export/             # markdown.py, pdf.py, templates
└── web/
    ├── routes/             # una por área (contracts/http-routes.md)
    ├── templates/
    ├── static/             # htmx.min.js local, CSS
    └── i18n/               # es, en (.po/.mo)
tests/
├── fixtures/               # feeds, páginas, robots.txt y respuestas de Anthropic grabadas
├── unit/                   # verificador, normalización, ranking, reglas de origen, correlación
├── integration/            # por historia, vía rutas HTTP contra PostgreSQL real
└── smoke/                  # test del puerto local con el Compose levantado
.github/workflows/
└── ci.yml                  # lint+tipos, tests, gitleaks, pip-audit, compose-smoke
```

**Structure Decision**: un solo proyecto (`src/atalaya`) con módulos por área de dominio, que
coinciden con las historias de usuario para poder implementar y probar cada historia por
separado. No hay frontend aparte: las plantillas viven en `src/atalaya/web`.

## Complexity Tracking

No hay violaciones de la constitución que justificar. Las dependencias de más peso (PyTorch CPU
para embeddings y las bibliotecas de sistema de WeasyPrint) están justificadas en
[research.md](./research.md) §7 y §13.

## Tareas obligatorias para `/speckit-tasks`

1. **Primera tarea de implementación, antes de cualquier código**: verificar que cada tema
   piloto tiene al menos 3 fuentes públicas con RSS o API, con robots.txt y condiciones de uso
   compatibles, y rellenar la tabla "Fuentes piloto verificadas" de
   [quickstart.md](./quickstart.md) ([research §19](./research.md)). **Si algún tema no llega
   a 3, se detiene la implementación y se consulta al usuario.**
2. **Calibración de umbrales** ([research §18](./research.md), [contracts/cli.md](./contracts/cli.md)):
   después de que la recogida funcione con fuentes reales y antes de implementar la agrupación
   y el ranking de señales. Incluye que el analista etiquete unos 30 pares por tema y que los
   valores resultantes y el método se anoten en research.md.

## Pendientes fuera de este comando

- Enmendar la constitución con `/speckit-constitution` para sustituir `TODO(STATE_DOC)` por
  `docs/ESTADO.md` (versión 1.0.1, PATCH).
- Ajustar en la spec el escenario 4 de la Historia 5 ("cambia su cita por un texto que no está
  en el documento"): con citas por fragmento el analista ya no escribe citas. Propuesta: "elige
  como cita frases de un documento recogido después de la fecha de corte, o una petición con un
  identificador de frase inexistente → la comprobación falla". La regla sigue protegida por el
  verificador.
