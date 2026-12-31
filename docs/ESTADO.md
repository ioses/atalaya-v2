# Estado del proyecto Atalaya

Documento único de estado (constitución, principio X). Debe coincidir con el código: si dice
algo que no se puede demostrar, es un defecto. Cada entrada indica con qué se verificó.

Última actualización: 2026-12-31 · Funcionalidad en curso: 001 (ciclo mínimo trazable),
rama `001-ciclo-minimo-trazable`. Hechas: Preparación (T001–T010), Base común (T011–T030),
Historias 1 a 4 y el código de la Historia 5 (T075–T086). Pendiente: Pulido (T087 en adelante;
de T087 faltan el título del informe y las licencias en inglés y traducir los conjuntos 1 y 2).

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

- **Primeras señales reales (2026-12-28)**, con confirmación del analista (tope 3 $):
  migración 0005 aplicada en la base real; fixture real `tests/fixtures/anthropic/
  compare_documents_real.json` con su test; recogidas manuales 19 (Programa Marco), 20 (IA) y
  21 (Cuba), las tres con `signals_status = proposed`: 10 señales propuestas por tema, ninguna
  aceptada ni descartada. Coste registrado en `model_calls`: 1,0326 $ (91 llamadas, todas `ok`:
  61 `compare_documents` por 0,6521 $ y 30 `propose_signals` por 0,3805 $). Evaluaciones de
  pares: 70 (9 por URL canónica, 1 por agencia, 60 por el modelo; 10 del mismo hecho).
  Granma volvió a fallar en la recogida 21 (robots.txt, error TLS).

- **Citas en las propuestas de señales (2026-12-28)**, 179 passed: `propose_signals/2` exige
  `title_segment_ids` y `justification_segment_ids` de los documentos de la señal; si cita frases
  ajenas, la propuesta se rechaza (`invalid_reference` en `model_calls`) y la recogida lo indica
  (test `test_propuesta_que_cita_frases_ajenas_a_la_senal_se_rechaza`). El detalle de la señal
  muestra las frases citadas. Migración `0006` aplicada en la base real. Las 30 señales
  anteriores no tienen citas (se propusieron con la versión 1).
- **Decisiones del analista (2026-12-28)**: 17 señales aceptadas (1, 2, 3, 7, 8, 10, 13, 14, 15,
  16, 17, 19, 21, 23, 24, 25, 26) y 12 descartadas (4, 5, 6, 9, 11, 12, 18, 20, 27, 28, 29, 30),
  por las rutas reales. La 22 se aceptó el 2026-12-29 con credibilidad 2, tras revisar su
  evidencia.
- **Granma (2026-12-29)**: el fallo es del sitio, no de nuestros certificados. Desde el equipo
  (curl con Schannel, Python con OpenSSL) y desde Docker la conexión a `www.granma.cu:443` a
  veces no se establece y, cuando sí, el saludo TLS tarda 16–19 s (nuestro tiempo de espera es
  20 s). Un certificado no válido daría un error de verificación, no un tiempo agotado.
- **Prensa Latina dada de alta (2026-12-29)**, reserva de T001: fuente 15, RSS
  `https://www.prensa-latina.cu/feed/`, es, fiabilidad C, licencia desconocida, vinculada al
  tema Cuba (palabras clave intactas). Primera recogida (22): 8 documentos guardados, 2
  descartados por no relevantes, `ok`. En esa recogida Granma sí respondió (12 guardados).
  La recogida propuso 10 señales nuevas (31–40), todas con citas de `propose_signals/2` y
  ninguna rechazada; coste 0,5817 $ (42 comparaciones por 0,4326 $ y 10 propuestas por
  0,1491 $). Dos de las señales nuevas (32, 33) vienen solo de Prensa Latina.
- **Historia 3, código (2026-12-29)**, 190 passed: drivers (propuesta con señales aceptadas como
  `<senal_no_fiable>`, edición, validación, rechazo), conjuntos de escenarios con dos drivers
  validados distintos, cuatro polos y aviso FR-021; migración `0007` aplicada en la base real;
  rutas de contracts/http-routes.md enlazadas desde la página del tema (tests en
  tests/integration/test_drivers.py, 11). T064–T069 marcadas.
- **Primeras propuestas reales de drivers (2026-12-29)**, por `POST /topics/{id}/drivers/propose`
  con `claude-opus-5-5`: Programa Marco, 5 drivers (llamada 144, 4.425 + 1.476 tokens,
  0,0472 $); IA, 6 drivers (llamada 145, 4.451 + 1.740 tokens, 0,0526 $). Todos propuestos y
  sin validar. Cuba queda pendiente hasta que el analista decida sobre las señales 31–40.
  Gasto total acumulado en `model_calls`: 1,7141 $.
- **Señal 38**: es el mismo ataque del 28 de diciembre que la 22 (misma madrugada, mismo puerto,
  Granma cita el pretexto de los drones y el desmentido de Rodríguez). No se unió a la 22.
- **Decisiones del analista (2026-12-29, tema Cuba)**: aceptadas 31, 32, 34, 39 y 40;
  descartadas 33, 35, 36, 37 y 38. La 22 sube a credibilidad 1 (la fuente oficial cubana también
  confirma el ataque); su justificación de credibilidad, generada antes, sigue diciendo que no se
  llega a la confirmación plena, y la evidencia de Granma no está entre sus documentos. La 38 se
  descartó porque el analista no puede editar el título de una señal propuesta.
- **Drivers validados (2026-12-29)**: los 5 de Programa Marco y los 6 de IA (1–11). Los
  conjuntos de escenarios no se han creado: falta la pregunta focal de cada tema.
- **Drivers de Cuba (2026-12-29)**: 7 propuestos (12–18) con las 11 señales aceptadas; llamada
  146, 6.869 + 1.916 tokens, 0,0658 $. Gasto total acumulado: 1,7799 $.
- **Justificación del analista al cambiar la credibilidad (FR-017b, T063a)**: migración `0008`
  aplicada; ruta `POST /signals/{id}/credibility`. Aplicada a la señal 22 (credibilidad 1,
  justificación del analista). Las señales cuya credibilidad cambió el analista antes de esta
  regla no tienen justificación propia; no queda registro de cuáles eran, salvo la 22.
- **Drivers 12–18 validados y tres conjuntos creados (2026-12-29)**: conjunto 1 (Programa Marco,
  ejes 3 y 2), 2 (IA, ejes 9 y 6) y 3 (Cuba, ejes 12 y 14). Ninguno con aviso FR-021; el de Cuba
  es el caso límite (comparten 2 de 4 señales), elegido a sabiendas por el analista.
- **Historia 4, código (2026-12-29)**, 199 passed, ruff y mypy limpios: escenarios, supuestos,
  indicadores y señales de apoyo (migración `0009` aplicada en la base real), prompt
  `propose_scenarios/1`, generación de los cuatro escenarios sin plausibilidad, edición con
  plausibilidad justificada, supuestos e indicadores (no se puede dejar un escenario sin ellos),
  validación del conjunto y vista 2×2 (tests en tests/integration/test_scenarios.py).
- **Principio III incumplido y comprobación por mutaciones (2026-12-29)**: los 8 tests de
  test_scenarios.py se escribieron después del código. Se comprobaron rompiendo a propósito, una
  a una, las reglas que protegen (script de mutaciones; cada archivo se restauró y se comprobó
  su hash). Resultado: las 8 mutaciones hacen fallar su test (plausibilidad por defecto,
  combinaciones repetidas, fallo del modelo oculto, señal no enviada, plausibilidad sin
  justificación, quitar el último supuesto, validar sin plausibilidad, resumen sin escapar). La
  de "plausibilidad sin justificación" la para además la restricción de la base
  (`ck_scenarios_plausibility_justified`). Una novena mutación, "validar sin indicador", **no la
  detectaba ningún test**: se añadió `test_no_se_valida_un_escenario_sin_indicador_de_alerta_temprana`,
  que falla con la mutación (303 en vez de 422) y pasa con el código. Desde ahora, test primero
  siempre.
- **Primera generación real de escenarios (2026-12-29)** por `POST /scenario-sets/{id}/generate`
  con `claude-opus-5-5`: conjunto 3, Cuba (llamada 147, 8.906 + 5.352 tokens, 0,1427 $);
  conjunto 1, Programa Marco (148, 6.207 + 5.133, 0,1275 $); conjunto 2, IA (149, 6.382 + 6.017,
  0,1459 $). Total 0,4161 $; acumulado 2,1960 $. Doce escenarios en borrador, sin plausibilidad y
  sin validar. T070–T074 marcadas.
- **Skill atalaya-prospectiva**: impacto e incertidumbre pasan a la escala 1–5 de la spec 001.
- **Edición del conjunto en borrador (T074a, 2026-12-29)**: test escrito primero y visto en rojo
  (405), después el código; 201 passed, ruff y mypy limpios.
- **Cuba, decisiones del analista (2026-12-29)**: plausibilidad de los cuatro escenarios con
  justificación (1 baja, 2 media, 3 media, 4 baja). Umbrales afinados: escenario 1, "al menos 100
  excarcelaciones"; escenario 2, "por encima de la media trimestral de 2026" (el corpus no tiene
  la cifra de interceptaciones de migrantes de la Guardia Costera; solo cargamentos de diésel).
  Como no hay ruta para editar un indicador, se añadió el nuevo y se eliminó el anterior. Nada
  validado todavía.
- **Plausibilidad de Programa Marco e IA y validación (2026-12-30)**, por `POST /scenarios/{id}`
  con los textos del analista (script Python en UTF-8): conjunto 1, escenarios 5 y 6 media, 7 y 8
  baja; conjunto 2, escenarios 9 y 11 media, 10 y 12 baja. `POST /scenario-sets/{id}/validate`
  → 303 en los tres: conjuntos 1–3 y escenarios 1–12 `validated` (consulta a la base); 0 filas
  con U+FFFD en las justificaciones.
- **Historia 5, código (T075–T086, 2026-12-30)**: tests escritos primero (test_verifier.py,
  test_reports.py, test_export.py) y vistos en rojo (ImportError: no existían los módulos);
  después migración `0010` (informes, afirmaciones, citas, historial, verificaciones,
  instantáneas y disparador que rechaza `UPDATE` en `report_snapshots`), verificador puro,
  prompt `generate_report/1`, generador, instantánea, edición, exportación Markdown y PDF
  (WeasyPrint) y rutas. 261 passed, 2 deselected; ruff y mypy (85 archivos) sin errores. El PDF
  del test se genera de verdad y se lee con `pypdf` (dependencia nueva, solo de desarrollo).
  Catálogos: 415 mensajes en es y en, los 108 nuevos traducidos.
- **Límite de salida del informe (2026-12-30)**: `ATALAYA_LLM_MAX_TOKENS_REPORT`, 32 000 por
  defecto; los demás propósitos siguen en 16 000 (tests primero: test_config.py y la petición
  real en test_reports.py y test_scenarios.py, en rojo antes del cambio). El SDK exige streaming
  por encima de unos 21 300 tokens, así que el proveedor usa siempre `messages.stream` y el
  simulador de los tests responde con eventos SSE. 262 passed; ruff y mypy sin errores.
- **Primer informe real (2026-12-30)**, Cuba, español, conjunto 3, corte 2026-12-30 18:03 UTC,
  con confirmación del analista (tope 0,60 $), por `POST /topics/3/reports` en un contenedor aparte
  con `ATALAYA_LLM_MAX_TOKENS_REPORT=18000` (el máximo que garantizaba el tope; el valor por
  defecto sigue en 32 000). Llamada 187: 48 128 tokens de entrada y 7 488 de salida, 0,3423 $.
  Informe 1 `verified`: 41 afirmaciones (19 hechos, 3 tendencias, 19 juicios) en las 8
  secciones, 65 citas, 0 fallos; 1 187 palabras; sin fuentes degradadas ni fuente dominante.
  Exportado a Markdown por `GET /reports/1/export.md` (200; la exportación volvió a verificar:
  2 verificaciones, ambas correctas) → estado `exported`. Sin PDF ni ediciones, a petición del
  analista. Coste acumulado 2,9792 $; entre la 149 y la 187 están además las recogidas
  periódicas del 2026-12-29 (llamadas 150–186, 0,4409 $).
- **Informes de Programa Marco e IA (2026-12-30)**, español, corte en el momento de generar,
  con confirmación del analista (tope 1 $), con `ATALAYA_LLM_MAX_TOKENS_REPORT=20000` (peor caso
  0,96 $). Informe 2 (Programa Marco, llamada 188: 17 385 + 5 936 tokens, 0,1883 $): 36
  afirmaciones (14 hechos, 1 tendencia, 21 juicios), 44 citas, 0 fallos, 1 150 palabras; aviso
  de fuente dominante: "Comisión Europea, I+D e innovación" aporta el 96 % de los documentos
  del tema y el 100 % de las citas. Informe 3 (IA, llamada 189: 19 162 + 7 459 tokens, 0,2258 $):
  41 afirmaciones (16 hechos, 5 tendencias, 20 juicios), 48 citas, 0 fallos, 1 293 palabras;
  aviso: "Federal Register, IA" aporta el 77 % de los documentos del tema y "Comisión Europea,
  estrategia digital" el 60 % de las citas. Ambos `verified`, sin exportar. Coste acumulado
  3,3933 $.
- **Valoración Admiralty en las notas (2026-12-30)**: cada nota al pie del Markdown y del PDF
  lleva fiabilidad de la fuente y credibilidad de la señal, p. ej. "[C3]"; credibilidades
  distintas de varias señales, "[C2/C3]"; documento que no es evidencia de ninguna señal del
  informe, 6 ("no se puede juzgar"). La credibilidad sale de la instantánea; la fiabilidad, de la
  fuente actual (la instantánea no la guarda). Sin líneas en blanco sobrantes en el Markdown.
  Test primero (rojo: faltaba "[B2]"); 263 passed, ruff y mypy sin errores. `.env.example`
  creado con todas las variables y sin valores reales; `git check-ignore` confirma que `.env`
  sigue ignorado.
- **Afirmación del analista en el informe 1 (2026-12-30)**, por `POST /reports/1/claims`: hecho
  en "Situación actual" ("Según Granma, órgano oficial cubano…"), citas D233.S86 y D233.S90–S91;
  autoría `analyst_written`, citas copiadas del documento, verificación correcta (informe 1 pasa
  de `exported` a `verified`). Las notas metodológicas de los informes 2 y 3 ya mencionaban la
  fuente dominante (aviso del sistema por documentos y por citas): no se añadió nada.
- **Fiabilidad de las fuentes guardada con el informe (2026-12-30)**: test primero (rojo:
  ImportError); la instantánea de los informes nuevos guarda `source_reliability` (fuentes del
  tema y de su evidencia), y la exportación la usa en las notas y en la lista de fuentes.
  Migración `0011`: anexo `report_snapshot_addenda`, solo de inserción (disparador que rechaza
  `UPDATE`), rellenado para los informes 1–3 con la fiabilidad vigente, que es la de la
  generación (ninguna fuente de sus temas se modificó después: `sources.updated_at <
  reports.created_at`). La instantánea de 1–3 no se modificó. 265 passed; ruff y mypy limpios.
- **PDF de los informes 1, 2 y 3 (2026-12-30)** por `GET /reports/{id}/export.pdf` (200, cada
  exportación volvió a verificar sin fallos): en `exports/` del proyecto (ignorada por git:
  contiene citas de medios con derechos reservados). Texto extraído con pypdf: fecha de corte,
  afirmación del analista con "(analista)" y valoraciones Admiralty presentes (Granma [C6]).
- **T087, catálogos (2026-12-30)**: test primero (tests/unit/test_i18n_complete.py: extrae los
  textos del código y las plantillas como `pybabel`; rojo: el inglés era copia del español). 111
  mensajes de las Historias 1 y 2 traducidos; solo quedan iguales en los dos idiomas "Drivers",
  "Error", "Social", "Legal" y "5 · Improbable". 415 mensajes en es y en; 269 passed; la interfaz
  en inglés muestra "Monitoring topics" (`GET /` con `lang=en`).
- **Mutaciones de la Historia 5 (2026-12-30)**: 11 de 11 cazadas por test_reports.py y
  test_export.py (evidencia pendiente no detectada, sin filtro de fecha de corte, exportación sin
  re-verificar, autoría no marcada, juicio sin confianza aceptado, señales no aceptadas, drivers
  no validados, conjunto en borrador, generar sin evidencia, borrado físico, estado fijo).
- **Decisión de diseño (Historia 5)**: sin `CHECK` de confianza en `claims`: un juicio sin
  confianza del modelo se guarda y bloquea el informe (regla 1) en vez de perder la llamada; la
  ruta del analista lo rechaza con 422. `citations.segment_ids` guarda los identificadores tal
  como llegan y `document_id` puede ser nulo, para que el verificador muestre identificadores
  inexistentes (data-model.md actualizado). Los escenarios, indicadores y la nota metodológica
  del informe salen de la instantánea, no de afirmaciones del modelo.

## Para funcionalidades futuras

- **003**: fusionar señales o añadir evidencia a una señal existente (caso 22–38), y permitir al
  analista editar el título de una señal propuesta.
- **003, verificador semántico (aviso, no bloqueo)**: el verificador actual comprueba que la cita
  existe y es literal, no que respalde lo que dice la afirmación. Una comprobación adicional
  (p. ej. con el modelo, registrada en `model_calls`) avisaría al analista cuando una cita no
  sostiene su afirmación, sin bloquear el informe. Caso de ejemplo, informe 1: "El nieto de Raúl
  Castro, interlocutor informal de Rubio, termina el año…" cita una frase que no dice
  "interlocutor de Rubio"; eso solo aparece en el título del documento, que no se puede citar.
- **002/003, más fuentes**: Programa Marco depende de la Comisión Europea (96 % de los documentos
  del tema, 100 % de las citas del informe 2): añadir fuentes fuera de la Comisión (Parlamento,
  Consejo, Estados miembros, centros de estudios, prensa especializada). IA está dominada por el
  Federal Register (77 % de los documentos del tema): añadir fuentes europeas y españolas
  (AESIA, Gobierno de España, AEPD, Comisión, prensa española).
- **T093 (recalibración)**: el par 22–38 es un "mismo hecho" real que quedó por debajo del umbral
  `same_fact` = 0,9168 y nunca llegó a compararse: similitud del documento 233 (Granma) con los de
  la 22: 0,8919 (doc 203), 0,8709 (159), 0,8633 (165); entre centroides de las señales, 0,8997.
  Es la versión de una parte (instalación "civil" frente a "militar") del mismo hecho.

### Ideas futuras (sin número de spec)

- **Simulación «¿y si…?»**, después de cerrar la 001.
  - Fase 1: escenarios ramificados.
  - Fase 2: juego de crisis por turnos (piloto: EE. UU.–Cuba).
  - Descartado: modelo numérico con probabilidades.
  - Reglas a valorar para la constitución:
    1. Lo simulado se marca siempre y nunca se mezcla con señales reales.
    2. Cada actor tiene ficha de objetivos, recursos y líneas rojas, con fuentes.
    3. Cada resultado enseña sus supuestos y reglas.
    4. No predice: explora opciones y detecta qué señales vigilar.
    5. Sus indicios nunca cuentan como evidencia ni suben la credibilidad de una señal.
  - Paso previo: partida de prueba de Cuba en un chat, 4–5 turnos, sin programar.

## No verificado

- **Señal 30** (descartada): sus documentos sí mencionan el bombardeo (D152.S1, D166.S10), pero
  como antecedente; su hecho propio eran las declaraciones posteriores. La validación de citas
  no habría rechazado esa propuesta; lo que la corrige es la instrucción nueva del prompt (el
  título describe el hecho propio del grupo), sin probar todavía con el modelo real. Varias señales tienen relación indirecta con el tema (p. ej.
  Irán, Siria, aprendizaje registrado en EE. UU.); el propio modelo lo dice en la
  justificación. En Programa Marco las 10 señales tienen un solo origen.

- **Regla de copia casi literal**: corregida el 2026-12-28 a petición del analista (sin frases
  de plantilla de la fuente y con al menos 3 frases comunes; tests en test_origins.py). No
  probada aún con datos reales.
- **"Enlace fuente original"**: fuera de la funcionalidad 001 (decisión del analista); la regla
  de URL canónica solo compara las URL de los documentos.
- **Selector de frases**: `GET /documents/{id}?for_report=` muestra las frases con sus
  identificadores para copiarlos; no hay selección con un clic.

- **Decisión del analista: traducción de escenarios (T087, 2026-12-30)**: propósito nuevo
  `translate_scenarios` (Sonnet, `claude-sonnet-5-5`, esfuerzo `medium`, configurable con
  `ATALAYA_LLM_MODEL_TRANSLATE` y `ATALAYA_LLM_EFFORT_TRANSLATE`) que traduce un conjunto
  validado a otro idioma como conjunto nuevo en borrador (`POST /scenario-sets/{id}/translations`;
  mismos ejes, polos, señales de apoyo, plausibilidades y confianzas; nombres de los ejes
  traducidos). El analista lo revisa y lo edita con las rutas y la pantalla de cualquier conjunto
  (la plausibilidad no se cambia: se decide en el original) y lo valida. Un informe en otro
  idioma usa solo la traducción validada; sin ella, `422` sin llamar al modelo y con mensaje
  claro (FR-026a, SC-018). Migración `0012` (idioma, `translation_of_id`, nombres de los ejes,
  una traducción por original e idioma; los conjuntos 1–3 quedan en `es`). Test primero
  (tests/integration/test_translations.py, 7 tests, rojo antes del código). Aún no se ha
  traducido ningún conjunto real: la llamada espera la confirmación del analista.
- **Decisión del analista: cuerpo y anexos del informe (FR-026, 2026-12-30)**: las 2–4 páginas
  se refieren al cuerpo. El cuerpo lleva las secciones con sus afirmaciones, la matriz 2×2 con
  una línea por escenario (nombre y plausibilidad) y los indicadores clave (el primero de cada
  escenario). Anexos A–E: escenarios completos, todos los indicadores, nota metodológica,
  fuentes y notas con citas; en el PDF empiezan en página nueva. El aviso de extensión mide el
  cuerpo (`reports.word_count`: afirmaciones fuera de la nota metodológica, nombres de los
  escenarios e indicadores clave). spec.md (FR-026, SC-017) y contracts/report-export.md
  actualizados. Test primero (2 tests nuevos en test_export.py y el de extensión de
  test_reports.py, en rojo antes del código).
- **PDF regenerados sin llamadas al modelo (2026-12-30)**: informes 1–3 por
  `GET /reports/{id}/export.pdf` y `.md` (cada exportación volvió a verificar sin fallos; la
  última llamada al modelo sigue siendo la 225). Páginas del cuerpo, contadas con pypdf hasta la
  página que empieza por "Anexos": informe 1 (Cuba) 4 de 16, informe 2 (Programa Marco) 4 de
  14, informe 3 (IA) 5 de 15. Palabras del cuerpo: 1 304, 1 240 y 1 418. En `exports/`.
- **Verificación conjunta (2026-12-30)**: 279 passed, 2 deselected; ruff "All checks passed!";
  mypy "Success: no issues found in 88 source files"; catálogos con 449 mensajes en es y en,
  ninguno sin traducir.

- **Traducción real del conjunto 3 (Cuba) al inglés (2026-12-31)**: confirmada por el analista
  con tope de 0,15 $; límite de salida acotado a 12 000 tokens para el peor caso (nuevo
  `ATALAYA_LLM_MAX_TOKENS_TRANSLATE`, 16 000 por defecto, test primero). Por la ruta real
  `POST /scenario-sets/3/translations`: 303 al conjunto 4. Llamada 226, `claude-sonnet-5-5`,
  esfuerzo `medium`, 7 709 tokens de entrada y 4 292 de salida, **0,0583 $**, resultado `ok`.
  El conjunto 4 está en `en`, en borrador, con los 4 escenarios y las plausibilidades del
  original (baja, media, media, baja); se revisa en http://127.0.0.1:8765/scenario-sets/4. Los
  conjuntos 1 y 2 no se han traducido (decisión del analista).
- **Maqueta compacta del PDF (2026-12-31)**: letra del cuerpo a 10,5 pt, interlineado 1,3,
  márgenes de 1,5–1,7 cm y espaciado de títulos y listas ajustado. Test primero: un informe con
  un cuerpo de unas 2 000 palabras (52 afirmaciones con nota, matriz e indicadores) ocupaba 5
  páginas de cuerpo (rojo) y ahora como mucho 4; el test comprueba también los 10,5 pt.
  PDF regenerados sin llamadas al modelo (la última sigue siendo la 226; cada exportación volvió
  a verificar sin fallos). Páginas del cuerpo: informe 1 (Cuba) 4 de 14 (la cuarta con 67
  palabras), informe 2 (Programa Marco) 3 de 11, informe 3 (IA) 4 de 12 (la cuarta con 132).
  Las páginas llenas tienen unas 500–570 palabras.
- **Indicadores clave editables (2026-12-31)**: marca `is_key` en cada indicador (migración
  `0013`; por defecto, el primero de cada escenario, también en los conjuntos 1–4: 4 claves en
  cada uno). El analista marca o desmarca cualquiera en la pantalla del conjunto
  (`POST /signposts/{id}/key`, solo en borrador; `422` si está validado); la generación marca el
  primero, un indicador añadido entra sin marca y la traducción copia las marcas. El cuerpo del
  informe muestra los marcados; la instantánea guarda la marca, y las instantáneas anteriores
  (informes 1–3) usan el primero de cada escenario. Test primero (test_scenarios.py,
  test_export.py, test_translations.py y tests/unit/test_report_length.py, en rojo antes).
  Los conjuntos 1–3 están validados: sus marcas ya no se pueden cambiar.
- **Revisión y validación del conjunto 4 por el analista (2026-12-31)**: textos enviados desde un
  archivo JSON UTF-8 por las rutas reales (`POST /scenarios/{id}` y `POST /signposts/{id}/key`,
  todas 303): A1/B1 renombrado a "Negotiated Exit Under the Squeeze" con dos cambios en su
  narrativa; nueva justificación de plausibilidad de "Transition Under Fire"; en ese escenario
  la marca clave pasa del indicador de ataques aéreos al de deserciones. Comprobado en la base.
  El analista validó después el conjunto 4.
- **Primer informe real en inglés: informe 4, Cuba (2026-12-31)**: confirmado por el analista con
  tope de 0,45 $; prompt medido antes (unos 48 000 tokens, calibrado con la llamada 187) y
  límite de salida acotado a 11 000 tokens (peor caso 0,41 $). Por la ruta real
  `POST /topics/3/reports` (conjunto 3, idioma `en`, corte = ahora): 303 a `/reports/4`; el
  informe usa el conjunto 4 (traducción validada). Llamada 227, `claude-opus-5-5`, esfuerzo
  `medium`, 47 388 tokens de entrada y 7 549 de salida, **0,3405 $**, resultado `ok`. Verificador:
  ejecución 21, `passed=true`, sin fallos; 41 afirmaciones, 69 citas a 14 documentos; corte
  2026-12-31 09:07 UTC; 1 300 palabras de cuerpo. Exportado a Markdown y PDF
  (`exports/informe-movimientos-de-ee-uu-respecto-a-cuba-en-2026-12-31.*`; cuerpo de 4 páginas
  de 14). Revisión de idioma fuera de las citas: cuerpo, matriz, anexos A–C y etiquetas en
  inglés, sin títulos de señales; quedan en español el nombre del tema en el título (y en el
  nombre del archivo, que además empieza por "informe-"), las licencias de las fuentes
  ("Derechos reservados (uso privado y cita)", "Dominio público") y los títulos originales de
  los documentos en el anexo D (dato bibliográfico, como las citas).
- **Verificación conjunta (2026-12-31)**: 285 passed, 2 deselected; ruff "All checks passed!";
  mypy "Success: no issues found in 88 source files"; 453 mensajes en es y en, ninguno sin
  traducir.

## Conocido como roto

- **Restos de español en informes en inglés (resto de T087, bloquea el cierre)**: en el informe 4
  el título usa el nombre del tema en español ("Report: Movimientos de EE. UU. respecto a
  Cuba", también en los metadatos del PDF), el archivo se llama "informe-…" y las licencias de
  las fuentes salen en español. Los conjuntos 1 y 2 no están traducidos (no autorizado), así
  que sus informes en inglés se bloquean con el mensaje de falta de traducción. Los drivers que
  no son ejes siguen en español en la instantánea (no salen en el informe exportado).

- **Conjuntos de escenarios 1–3 con texto dañado (2026-12-29)**: la pregunta focal y los polos se
  enviaron con curl desde Git Bash como argumentos y las letras con tilde se guardaron como
  U+FFFD (p. ej. "Transici�n negociada"). El modelo recibió ese texto al generar los escenarios;
  las narrativas responden a la pregunta y a los polos previstos. **Resuelto el 2026-12-29**: el
  analista decidió mantener los escenarios y corregir el texto por una ruta nueva (T074a,
  `POST /scenario-sets/{id}`, test primero); los tres conjuntos tienen ya los textos exactos del
  analista. Una búsqueda de U+FFFD en las 54 columnas de texto de la base (temas, palabras clave,
  fuentes, documentos, señales, drivers, escenarios…) encontró solo esos 9 campos de
  scenario_sets; ninguna palabra clave estaba dañada. Tras la corrección: 0 filas.

- 2026-12-27: la recogida automática de arranque guardó 6 documentos del Federal Register solo con
  el resumen, antes de cambiar su mapeo al texto completo. Se borraron esos 6 documentos y sus 2
  registros de recogida para que esas fuentes volvieran a recoger 30 días con texto completo.
- 2026-12-27: una recogida falló con HTTP 500 por bytes NUL en un texto real; se deshizo entera.
  Corregido (limpieza de caracteres de control) y con test de regresión.
- 2026-12-28: 10 documentos del Federal Register IA (ids 113, 115, 116, 117, 119, 123, 125,
  126, 127, 128) no cumplen el filtro nuevo por tipo (comprobado contra la API). Solo están en el
  tema IA y aparecen en 17 de los 30 pares de IA ya etiquetados. Sin borrar: pendiente de la
  decisión del analista. Decisión: se conservan.
