# Contrato: comandos de línea de órdenes

Se ejecutan dentro del contenedor: `docker compose run --rm app atalaya <comando>`.

## `atalaya calibrate sample`

Prepara los pares de documentos para calibrar los umbrales de similitud (research §18).

| Opción | Por defecto | Significado |
|---|---|---|
| `--per-topic N` | 30 | pares por tramos de similitud, por tema |
| `--neighbors N` | 20 | pares de vecinos más próximos, por tema |
| `--topic ID` | todos | un solo tema; el archivo se llama `calibration/pares-<tema>-AAAA-MM-DD.csv` |
| `--out RUTA` | `calibration/pares-AAAA-MM-DD.csv` | archivo de salida; si ya existe se usa `-2`, `-3`… (nunca se sobrescribe un CSV) |
| `--seed N` | 2026 | semilla del muestreo, para que sea reproducible |

- Antes de muestrear calcula el embedding de los documentos que aún no lo tengan (solo rellena
  `documents.embedding`, que está vacío; no cambia nada más).

- Requiere documentos recogidos en los tres temas; si un tema tiene menos de 20 documentos,
  termina con error y lo indica.
- Elige pares del mismo tema repartidos por tramos de similitud e incluye pares de fuentes
  distintas.
- Además añade pares de vecinos más próximos: para cada documento, el más parecido de otra
  fuente o de la misma fuente con fecha conocida a ±5 días; se quedan los de mayor similitud.
  Si los primeros vecinos no dan suficientes pares distintos, completa con los segundos, luego
  los terceros. (Con pocos documentos, los tramos casi no traen pares del mismo hecho.)
- No repite pares que ya estén en algún `calibration/pares-*.csv` (etiquetados o pendientes).
- CSV en UTF-8 con BOM y separador `;` (Excel en español lo abre en columnas); la similitud
  lleva coma decimal. El orden de las filas es aleatorio para no sugerir la respuesta. Columnas: `par_id`, `tema`, `doc_a_id`,
  `doc_a_url`, `doc_a_titulo`, `doc_a_inicio`, `doc_a_fecha`, `doc_b_id`, `doc_b_url`,
  `doc_b_titulo`, `doc_b_inicio`, `doc_b_fecha`, `similitud`, `mismo_hecho` (vacía), `origen`
  (vacía). `*_inicio` son las primeras frases del documento, para que el analista decida sin
  abrir la URL.

## `atalaya calibrate fit RUTA`

Lee el CSV etiquetado y calcula los umbrales.

- Admite uno o varios CSV, con separador `;` o `,`, coma o punto decimal y fechas en formato
  AAAA-MM-DD o DD/MM/AAAA (como las guarda Excel).
- Valores admitidos: `mismo_hecho` ∈ {`sí`, `si`, `no`}; `origen` ∈ {`mismo`, `independiente`,
  `no_se_sabe`}. Filas sin etiquetar o con otros valores → error con el número de fila.
- `--dry-run`: muestra el informe completo (umbrales, positivos y negativos de cada uno, matrices
  de confusión con precisión y exhaustividad, advertencias) y no escribe ningún archivo.
- Si algún umbral no se puede fijar (por ejemplo, ningún umbral de mismo origen alcanza precisión
  0,95), lo indica en las advertencias y no guarda nada: termina con error.
- Escribe `config/thresholds.toml` (`same_fact`, `same_fact_window_days`, `same_origin`,
  `undetermined_low`, fecha, número de pares) y un informe con la matriz de confusión de cada
  umbral.
- Guarda una copia del CSV **sin las columnas de texto** (`*_titulo`, `*_inicio`) en
  `calibration/`, para versionarla sin contenido de las fuentes.
- No modifica señales ya existentes: los umbrales nuevos se aplican desde la siguiente
  recogida.

## `atalaya serve`

Arranca la aplicación. Se niega a escuchar en una dirección que no sea loopback salvo que
`ATALAYA_IN_CONTAINER=true` (solo lo fija el Compose, que publica el puerto en 127.0.0.1).
