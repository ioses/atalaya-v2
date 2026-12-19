# Contrato: comandos de línea de órdenes

Se ejecutan dentro del contenedor: `docker compose run --rm app atalaya <comando>`.

## `atalaya calibrate sample`

Prepara los pares de documentos para calibrar los umbrales de similitud (research §18).

| Opción | Por defecto | Significado |
|---|---|---|
| `--per-topic N` | 30 | pares por tema |
| `--out RUTA` | `calibration/pares-AAAA-MM-DD.csv` | archivo de salida |

- Requiere documentos recogidos en los tres temas; si un tema tiene menos de 20 documentos,
  termina con error y lo indica.
- Elige pares del mismo tema repartidos por tramos de similitud e incluye pares de fuentes
  distintas.
- CSV (UTF-8 con BOM para que Excel lo abra bien), columnas: `par_id`, `tema`, `doc_a_id`,
  `doc_a_url`, `doc_a_titulo`, `doc_a_inicio`, `doc_a_fecha`, `doc_b_id`, `doc_b_url`,
  `doc_b_titulo`, `doc_b_inicio`, `doc_b_fecha`, `similitud`, `mismo_hecho` (vacía), `origen`
  (vacía). `*_inicio` son las primeras frases del documento, para que el analista decida sin
  abrir la URL.

## `atalaya calibrate fit RUTA`

Lee el CSV etiquetado y calcula los umbrales.

- Valores admitidos: `mismo_hecho` ∈ {`sí`, `no`}; `origen` ∈ {`mismo`, `independiente`,
  `no_se_sabe`}. Filas sin etiquetar o con otros valores → error con el número de fila.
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
