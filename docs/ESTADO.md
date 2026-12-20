# Estado del proyecto Atalaya

Documento único de estado (constitución, principio X). Debe coincidir con el código: si dice
algo que no se puede demostrar, es un defecto. Cada entrada indica con qué se verificó.

Última actualización: 2026-12-20 · Funcionalidad en curso: 001 (ciclo mínimo trazable),
rama `001-ciclo-minimo-trazable`.

## Verificado (con evidencia)

- **T001, fuentes piloto (2026-12-20)**: cada tema tiene al menos 3 fuentes públicas con RSS o
  API que responden, robots.txt permitido y condiciones de uso compatibles: Programa Marco 5,
  IA en la administración pública 3, EE. UU.–Cuba 4. Verificado con descargas reales de cada
  canal, `urllib.robotparser` y lectura de los avisos legales (los del Parlamento Europeo y del
  Federal Register, revisados por el analista en el navegador). Detalle en
  `specs/001-ciclo-minimo-trazable/quickstart.md`, "Fuentes piloto verificadas".
- **T002–T003, proyecto y dependencias (2026-12-20)**: `uv lock` resuelve 139 paquetes;
  PyTorch instalado desde el índice de CPU (`torch 2.16.0+cpu`). Esqueleto de paquetes según
  `plan.md`.
- **T006, T007, T009, T010 (2026-12-20)**: `.env` ignorado por git (`git check-ignore -v .env`
  → `.gitignore:2`) y `.env.example` versionado; `uv run pre-commit run --all-files` pasa
  (gitleaks, ruff lint, ruff formato, mypy); `uv run ruff check .`, `uv run ruff format --check .`
  y `uv run mypy` sin errores; `config/model_prices.toml` y los YAML de Compose, CI y pre-commit
  se cargan sin error.

## No verificado

- **Docker**: el Dockerfile y el docker-compose.yml (T004–T005) están escritos pero no se han
  construido ni arrancado, porque Docker no está instalado en el equipo de desarrollo.
- **CI** (T008): el flujo de GitHub Actions no se ha ejecutado todavía. Cuando se ejecute,
  fallarán los jobs `tests` (pytest sale con código 5 porque aún no hay tests) y
  `compose-smoke` (no existe la aplicación ni `tests/smoke`) hasta completar la fase
  Foundational.
- **Imagen base**: el editor avisa de 2 vulnerabilidades críticas y 1 alta en `python:3.12-slim`;
  sin revisar.
- **Aplicación**: no existe aún ningún código de la aplicación ni ningún test (empiezan en la
  fase Foundational, T011–T030). Tampoco existe `/health`.

## Conocido como roto

- Ninguno registrado.

## Decisiones pendientes de revisar

- Fuentes con licencia "desconocida" (EARTO, Granma, CiberCuba): uso local y privado; solo citas
  breves con enlace; revisar en la funcionalidad 002.
- EUA permite solo uso no comercial: revisar si Atalaya pasa a uso comercial.
