# Data Model: Ciclo mínimo de prospectiva trazable

Una sola base de datos PostgreSQL 16 con pgvector. Todas las tablas tienen `id bigint` como
clave primaria (identidad), y `created_at` / `updated_at` (`timestamptz`) salvo que se indique.
Las referencias a requisitos (FR-xxx, SC-xxx) remiten a [spec.md](./spec.md).

Convenciones:

- "Desconocido" nunca se representa con un valor inventado: se usa un campo de estado
  explícito (`*_status = 'unknown'`) y el valor queda `NULL`, con una restricción `CHECK` que
  impide incoherencias.
- Los estados son tipos `enum` de PostgreSQL.
- Las validaciones marcadas "app" se hacen en el servicio de dominio (con test); las marcadas
  "BD" son restricciones de la base de datos.

## 1. Temas y fuentes

### topics (Tema)

| Campo | Tipo | Reglas |
|---|---|---|
| name | text | obligatorio, único |
| description | text | obligatorio |
| regions | text[] | puede estar vacío |
| horizon_year | int | obligatorio, ≥ año actual (app) |
| initial_window_days | int | obligatorio, por defecto 30, entre 1 y 365 (BD) — FR-004a |

### topic_keywords

| Campo | Tipo | Reglas |
|---|---|---|
| topic_id | fk topics | |
| term | text | obligatorio, sin espacios al principio o al final |
| language | text (ISO 639-1) | `es`, `en` o el idioma de alguna fuente del tema (app) — FR-001 |

- Único `(topic_id, language, lower(term))`.
- Cada tema MUST tener al menos una palabra clave `es` y una `en` (app).

### sources (Fuente)

| Campo | Tipo | Reglas |
|---|---|---|
| name | text | obligatorio |
| homepage_url | text | obligatorio |
| channel | enum `rss`, `api` | obligatorio — FR-006 |
| channel_url | text | obligatorio; URL del feed o del endpoint |
| api_mapping | jsonb | obligatorio si `channel = api` (BD `CHECK`); obligatorios `list_path`, `title`, `content`, `url`; opcionales `published`, `language` y `full_text_url` (URL del texto completo, contracts/connectors.md) |
| language | text (ISO 639-1) | obligatorio — FR-003 |
| license_status | enum `known`, `unknown` | obligatorio |
| license | text | obligatorio si `license_status = known`, `NULL` si no (BD `CHECK`) |
| reliability | enum `A`…`F` | obligatorio (Admiralty/OTAN) |
| tos_confirmed_at | timestamptz | `NULL` = no confirmada → no se recoge (FR-005) |
| status | enum `active`, `degraded` | por defecto `active` |
| consecutive_failures | int | ≥ 0; al llegar a 3 → `degraded`; una recogida correcta lo pone a 0 y `active` |
| oldest_available_at | timestamptz | fecha del documento más antiguo obtenido en la primera recogida |

### topic_sources

- `(topic_id, source_id)` clave primaria compuesta.
- Un tema tiene entre 3 y 6 fuentes (app, al guardar el tema) — FR-002.

## 2. Recogida y documentos

### collection_runs (Recogida)

| Campo | Tipo | Reglas |
|---|---|---|
| topic_id | fk topics | |
| kind | enum `periodic`, `manual`, `initial` | |
| started_at / finished_at | timestamptz | |
| signals_status | enum `proposed`, `skipped_model_unavailable`, `skipped_no_candidates`, `skipped_uncalibrated` | FR-037a; `skipped_uncalibrated` si faltan umbrales (research §8) |
| signals_error | text | mensaje mostrado al analista si el modelo falló |

### collection_run_sources

Una fila por fuente y recogida.

| Campo | Tipo | Reglas |
|---|---|---|
| run_id, source_id | fk | |
| outcome | enum `ok`, `failed`, `blocked_tos` | |
| saved | int | documentos nuevos guardados |
| discarded_irrelevant | int | FR-007 |
| discarded_duplicate | int | |
| blocked_robots | int | FR-005 |
| error | text | si `failed` |

### documents (Documento / evidencia)

| Campo | Tipo | Reglas |
|---|---|---|
| source_id | fk sources | obligatorio |
| url | text | obligatorio |
| title | text | puede ser vacío |
| content | text | obligatorio; texto original tal como se recogió (FR-010) |
| content_hash | char(64) | SHA-256 del contenido normalizado; obligatorio |
| language | text | obligatorio |
| published_status | enum `known`, `unknown` | |
| published_at | timestamptz | `NULL` si `unknown` (BD `CHECK`) — FR-009 |
| license_status / license | como en `sources` | copia de la licencia de la fuente al recoger |
| retrieved_at | timestamptz | obligatorio |
| run_id | fk collection_runs | |
| embedding | vector(384) | obligatorio una vez calculado |
| origin_group_id | fk origin_groups | |

- Único `(source_id, content_hash)` (BD).
- Inmutable tras su inserción, salvo `embedding` y `origin_group_id` (app; sin rutas de edición).
- Sin todos los campos obligatorios no se inserta (BD `NOT NULL`) — FR-008.

### document_segments (frases)

Se crean al guardar el documento, en la misma transacción (research §17).

| Campo | Tipo | Reglas |
|---|---|---|
| document_id | fk documents | |
| idx | int | posición de la frase, desde 1 |
| start_char, end_char | int | posiciones en `documents.content`; `0 ≤ start < end ≤ longitud` (app) |

- Clave primaria `(document_id, idx)`. Identificador público: `D{document_id}.S{idx}`.
- El texto de la frase es siempre `content[start_char:end_char]`; no se guarda copia.
- Las frases de un documento no se solapan y están ordenadas (app, con test).
- Inmutables, como el documento.

### document_topics

- `(document_id, topic_id)` clave compuesta y `matched_keywords text[]`.
- Es la relación que comprueba "la evidencia pertenece al tema" (FR-030).

### origin_groups

| Campo | Tipo | Reglas |
|---|---|---|
| kind | enum `single`, `agency`, `near_duplicate`, `canonical`, `undetermined` | |
| marker | text | p. ej. "EFE", URL canónica |

- Orígenes independientes de una señal = número de `origin_group_id` distintos entre sus
  documentos. `undetermined` se usa cuando no se puede demostrar independencia (FR-013).
- `near_duplicate` = copia casi literal por la regla de frases idénticas (research §8), no por
  similitud de embeddings. Un grupo se crea a partir de reglas o de evaluaciones de pares
  (`document_pair_assessments`); un `independiente` del modelo nunca separa documentos de la
  misma fuente ni documentos unidos por una regla.

### document_pair_assessments

Resultado del paso 2 de la comparación de un par candidato (research §8). Se calcula una vez por
par y no se recalcula.

| Campo | Tipo | Reglas |
|---|---|---|
| document_a_id, document_b_id | fk documents | `document_a_id < document_b_id`; único por par |
| similarity | real | similitud coseno del paso 1 (≥ `same_fact` al evaluar) |
| decided_by | enum `rule_canonical`, `rule_near_duplicate`, `rule_agency`, `model` | qué resolvió el par; con `rule_agency` el modelo decide solo `same_fact` |
| same_fact | bool | |
| origin | enum `same`, `independent`, `unknown` | `unknown` cuenta como un solo origen |
| marker | text | agencia o URL canónica si lo decidió una regla |
| same_fact_segment_ids, origin_segment_ids | text[] | frases que lo justifican (`D{id}.S{n}`), solo de los dos documentos del par; vacías si lo decidió una regla |
| model_call_id | fk model_calls | `NULL` si no hubo llamada |

- Inmutable tras su inserción (app; sin rutas de edición).
- Si la llamada al modelo falla, no se guarda fila: el par se reintenta en la siguiente
  recogida y la recogida queda con `signals_status = skipped_model_unavailable`.

## 3. Señales

### signals (Señal)

| Campo | Tipo | Reglas |
|---|---|---|
| topic_id | fk topics | |
| title | text | obligatorio |
| summary | text | obligatorio |
| justification | text | obligatorio |
| title_segment_ids, justification_segment_ids | text[] | frases (`D{id}.S{n}`) de sus propios documentos que sostienen título y justificación; vacías en señales del analista y en las propuestas antes del 2026-12-28 |
| steep_primary | enum S,T,E,En,P,L,Sec | obligatorio |
| steep_secondary | enum[] | |
| steep_tie | bool | `true` si el modelo indica empate entre dimensiones: la señal se marca para que el analista elija la dimensión principal, sin forzarla (principio VII) |
| credibility | smallint 1–6 | obligatorio (BD `CHECK`) |
| credibility_justification | text | obligatorio; la del sistema incluye nº de orígenes y casos indeterminados; si el analista cambia la credibilidad, la sustituye su texto literal (FR-017b) |
| credibility_justification_by | enum `system`, `analyst` | quién escribió la justificación de la credibilidad; por defecto `system` |
| independent_origins | int | calculado |
| undetermined_origins | int | calculado: cuántos de esos orígenes son indeterminados (contados como uno); aparece en la justificación de la credibilidad |
| relevance, novelty | real 0–1 | calculados |
| weak_candidate | bool | propuesta en un hueco reservado — FR-014 |
| authored_by | enum `system`, `analyst` | FR-017a |
| status | enum `proposed`, `accepted`, `discarded` | |
| needs_review | bool | `true` si llega evidencia a una aceptada — FR-015 |
| new_evidence_since_decision | int | contador para descartadas (y aceptadas) |
| decided_at | timestamptz | última decisión del analista |
| proposed_in_run_id | fk collection_runs | `NULL` si la creó el analista |
| model_call_id | fk model_calls | llamada que redactó la propuesta; `NULL` si la creó el analista |
| centroid | vector(384) | media de los embeddings de sus documentos |

Transiciones:

```text
system:  proposed ──aceptar──▶ accepted ──descartar──▶ discarded
             └────descartar──▶ discarded
analyst: (crear) ──▶ accepted
accepted + evidencia nueva ──▶ accepted, needs_review = true
accepted, needs_review ──revisar(confirmar)──▶ accepted, needs_review = false (evidencia → revisada)
accepted, needs_review ──revisar(descartar)──▶ discarded
discarded + evidencia nueva ──▶ discarded, new_evidence_since_decision += n (nunca se reabre sola)
```

### signal_evidence

| Campo | Tipo | Reglas |
|---|---|---|
| signal_id, document_id | fk | clave compuesta |
| added_at | timestamptz | |
| reviewed | bool | `true` si se añadió antes de la decisión o el analista ya la revisó |

- Solo se pueden citar en informes las evidencias con `reviewed = true` (FR-015, FR-030).
- Una señal creada por el analista requiere ≥ 1 documento del mismo tema (app).

## 4. Drivers y escenarios

### drivers

| Campo | Tipo | Reglas |
|---|---|---|
| topic_id | fk | |
| name, description | text | obligatorios |
| impact | smallint 1–5 | obligatorio + `impact_justification` |
| uncertainty | smallint 1–5 | obligatorio + `uncertainty_justification` |
| status | enum `proposed`, `validated`, `rejected` | |
| authored_by | enum `system`, `analyst` | |
| model_call_id | fk model_calls | `NULL` si lo creó el analista |

### driver_signals

- `(driver_id, signal_id)`. Solo señales `accepted` del mismo tema (app).

### scenario_sets (Conjunto de escenarios 2×2)

| Campo | Tipo | Reglas |
|---|---|---|
| topic_id | fk | |
| focal_question | text | obligatorio — FR-023 |
| horizon_year | int | obligatorio |
| axis_a_driver_id, axis_b_driver_id | fk drivers | distintos, ambos `validated` |
| axis_a_pole_1, axis_a_pole_2, axis_b_pole_1, axis_b_pole_2 | text | obligatorios y no vacíos — FR-020 |
| correlation_warning | bool | calculado — FR-021 |
| status | enum `draft`, `validated` | |
| model_call_id | fk model_calls | llamada que generó los cuatro escenarios (o la traducción) |
| language | text `es`/`en` | idioma de los textos del analista; los conjuntos anteriores a 0012 son `es` |
| translation_of_id | fk scenario_sets, nulo | en una traducción, el conjunto original (validado); como mucho una traducción por original e idioma — FR-026a |
| axis_a_label, axis_b_label | text, nulo | nombres de los ejes en el idioma de una traducción (obligatorios en ella); el original usa el nombre de sus drivers |

Regla FR-021: con S(a) y S(b) las señales de apoyo de cada eje, aviso si
`|S(a) ∩ S(b)| > |S(a)| / 2` o `|S(a) ∩ S(b)| > |S(b)| / 2`.

### scenarios

| Campo | Tipo | Reglas |
|---|---|---|
| set_id | fk | |
| pole_a, pole_b | smallint 1–2 | único `(set_id, pole_a, pole_b)`: exactamente 4 — FR-022 |
| name, narrative, logic | text | obligatorios para validar |
| plausibility | enum `low`, `medium`, `high` | `NULL` hasta que la asigne el analista; sin valor por defecto — FR-025 |
| plausibility_justification | text | obligatorio si hay plausibilidad (BD `CHECK`) |
| implications | text | |
| status | enum `draft`, `validated` | validar exige ≥ 1 supuesto, ≥ 1 indicador y plausibilidad ; no se puede eliminar el último supuesto ni el último indicador; un conjunto validado ya no se modifica |

### scenario_assumptions

- `scenario_id`, `text` (obligatorio), `confidence` enum `low`/`medium`/`high`.

### scenario_signposts (Indicador de alerta temprana)

- `scenario_id`, `observable`, `threshold`, `tracking_source` — los tres obligatorios (FR-024).
- `is_key` (bool): indicador clave, va al cuerpo del informe (FR-026). Por defecto, el primero de
  cada escenario (también en los conjuntos anteriores a la migración 0013); el analista lo cambia
  mientras el conjunto está en borrador. Una traducción copia las marcas del original.

### scenario_signals

- `(scenario_id, signal_id)`, señales aceptadas del tema.

## 5. Informes

### reports (Informe)

| Campo | Tipo | Reglas |
|---|---|---|
| topic_id | fk | |
| scenario_set_id | fk | conjunto `validated` |
| language | enum `es`, `en` | |
| cutoff_at | timestamptz | obligatorio; por defecto el momento de generar — FR-027 |
| status | enum `draft`, `blocked`, `verified`, `exported` | ver transiciones |
| snapshot_id | fk report_snapshots | obligatorio tras generar |
| word_count | int | palabras del cuerpo: afirmaciones no eliminadas fuera de la nota metodológica, nombres de los escenarios e indicadores clave; aviso antes de exportar si queda fuera de 800–2000 (FR-026), sin bloquear |
| dominance_warning | jsonb | `{"topic": {source, percent} \| null, "citations": {source, percent} \| null}`: fuente que supera el 60 % de los documentos del tema al generar y de las citas del informe (se recalcula en cada verificación) — FR-034 |
| degraded_sources | jsonb | fuentes degradadas del tema al generar — FR-004 |
| model_call_id | fk model_calls | llamada que generó el borrador |

Transiciones:

```text
(generar) ──verificar──▶ verified | blocked
verified/blocked ──editar/eliminar/añadir──▶ (verificar) ──▶ verified | blocked
verified ──exportar (re-verifica)──▶ exported
exported ──editar──▶ (verificar) ──▶ verified | blocked
```

Solo `verified` y `exported` permiten descargar exportaciones.

### claims (Afirmación)

| Campo | Tipo | Reglas |
|---|---|---|
| report_id | fk | |
| section | enum `summary`, `current_situation`, `key_signals`, `drivers`, `scenarios`, `implications`, `signposts`, `methodology` | |
| position | int | orden dentro de la sección |
| text | text | obligatorio |
| kind | enum `fact`, `trend`, `judgment` | |
| confidence | enum `low`, `medium`, `high` | obligatorio si `judgment`: lo comprueba el verificador (regla 1) y la ruta del analista lo rechaza con 422. Sin `CHECK` en BD, para que un borrador del modelo con un juicio sin confianza quede guardado y bloqueado con el fallo visible en vez de perderse (contracts/llm-outputs.md §5) |
| authorship | enum `system`, `analyst_edited`, `analyst_written` | FR-031a |
| deleted_at | timestamptz | borrado lógico para conservar el historial (FR-031) |

### citations (Cita)

| Campo | Tipo | Reglas |
|---|---|---|
| claim_id | fk claims | |
| segment_ids | text[] | identificadores tal como llegaron del modelo o del analista; es lo que comprueba el verificador |
| document_id | fk documents | `NULL` si los identificadores están mal formados, son de varios documentos o el documento no existe |
| first_segment_idx, last_segment_idx | int | frases citadas, contiguas: `first ≤ last`, como mucho 3 frases (configurable); `NULL` si no se pueden resolver |
| quote | text | copia que hace el sistema de `content[start(first):end(last)]`; nunca la escribe el modelo ni el analista; vacía si las frases no se pueden resolver |

- Las frases se referencian como `(document_id, idx)`; el verificador comprueba que existen
  (no hay clave foránea compuesta para poder mostrar el fallo al analista en lugar de un error
  de base de datos).
- `fact` y `trend` sin citas → fallo del verificador (no restricción de BD, por el mismo
  motivo).

### claim_edits

- `claim_id`, `action` enum `edit`/`delete`/`add`, `before jsonb`, `after jsonb`, `at`.

### verification_runs

- `report_id`, `run_at`, `passed bool`, `failures jsonb` (lista de `{claim_id, rule, detail}`).

### report_snapshots (Instantánea)

| Campo | Tipo | Reglas |
|---|---|---|
| report_id | fk | |
| payload | jsonb | copia de los elementos validados usados (señales con sus evidencias revisadas, drivers, ejes y polos, escenarios con supuestos e indicadores), fecha de corte, proveedor, **modelo y esfuerzo configurados para cada propósito** (señales, drivers, escenarios, informe), modelo real de cada elemento según su `model_call_id`, versión de prompts, umbrales calibrados y versión de la app |
| created_at | timestamptz | |

- Inmutable: no existe ninguna ruta de actualización y un disparador de BD rechaza `UPDATE`
  (FR-033, SC-008).

## 6. Registro de uso de modelos

### model_calls

| Campo | Tipo | Reglas |
|---|---|---|
| provider | text | `anthropic` — FR-038 |
| model | text | |
| purpose | enum `propose_signals`, `compare_documents`, `propose_drivers`, `propose_scenarios`, `translate_scenarios`, `generate_report` | obligatorio; determina el modelo según la configuración por propósito (`compare_documents` usa la de señales) |
| effort | text | esfuerzo enviado |
| input_tokens, output_tokens | int | `NULL` si la llamada falló antes de respuesta |
| estimated_cost_usd | numeric(10,4) | `NULL` si el modelo no está en la tabla de precios |
| related_type, related_id | text, bigint | elemento asociado (tema, recogida, conjunto, informe) |
| outcome | enum `ok`, `error`, `refusal`, `max_tokens` | |
| error | text | mensaje sin contenido de documentos |

- Nunca se guarda el prompt ni el contenido de documentos en esta tabla.

## 7. Valores derivados (no se guardan, se calculan)

- **Dominancia de fuente en el tema**: por tema, proporción de `document_topics` por fuente;
  aviso si alguna > 60 % (FR-034, SC-006).
- **Secciones vacías del informe**: secciones sin ninguna afirmación no eliminada; se avisa
  antes de exportar, sin bloquear (caso límite de la spec).
- **Dominancia en el informe**: proporción de citas por fuente en el informe; si alguna > 60 %,
  se guarda en `reports.dominance_warning` y aparece en la nota metodológica.
