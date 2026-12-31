# Contrato: rutas HTTP

La aplicación es web renderizada en servidor (Jinja2 + HTMX). Las rutas devuelven HTML
completo, o un fragmento HTML cuando la petición trae la cabecera `HX-Request: true`. No hay
API JSON pública en esta funcionalidad, salvo `/health`.

Reglas comunes:

- Solo se aceptan peticiones con cabecera `Host` igual a `127.0.0.1[:puerto]` o
  `localhost[:puerto]`; cualquier otra → `400`.
- Toda petición que cambia datos (`POST`, `PUT`, `DELETE`) exige token CSRF válido (campo
  `csrf_token` o cabecera `X-CSRF-Token`) y `Origin` local → si no, `403`.
- Errores de validación → `422` con el formulario y los mensajes por campo, en el idioma de la
  interfaz.
- Error del modelo de IA (no disponible, rechazo, límite) → `503` con mensaje visible y opción
  de reintentar; nada se guarda a medias (FR-037a).
- Idioma de la interfaz: `POST /lang` con `es` o `en` (cookie).

## Salud

| Método y ruta | Respuesta |
|---|---|
| `GET /health` | `200` `{"status":"ok","db":"ok"}`; `503` si la base de datos no responde. Sin datos de negocio. |

## Temas y fuentes (Historia 1)

| Método y ruta | Qué hace | Resultado |
|---|---|---|
| `GET /` | Lista de temas con avisos (fuente dominante, fuentes degradadas, señales pendientes de revisión) | HTML |
| `GET /topics/new` | Formulario de tema | HTML |
| `POST /topics` | Crea tema con palabras clave, periodo inicial y 3–6 fuentes | `303` a `/topics/{id}`; `422` si hay < 3 o > 6 fuentes, falta palabra clave `es`/`en`, o idioma de palabra clave no admitido |
| `GET /topics/{id}` | Vista del tema: fuentes y su estado, última recogida, avisos | HTML |
| `GET /topics/{id}/edit`, `POST /topics/{id}` | Edita tema | como crear |
| `POST /sources` | Crea fuente (canal, URL del canal, idioma, licencia o "desconocida", fiabilidad A–F, confirmación de condiciones de uso) | `303`; `422` si falta un campo obligatorio |
| `POST /sources/{id}` | Edita fuente | como crear |

## Recogida y señales (Historia 2)

| Método y ruta | Qué hace | Resultado |
|---|---|---|
| `POST /topics/{id}/collect` | Recogida manual | `303` a la vista de la recogida; `409` si ya hay una en curso para el tema |
| `GET /topics/{id}/runs/{run_id}` | Resultado por fuente: guardados, descartados, duplicados, bloqueados por robots.txt, errores; estado de propuesta de señales (incluido "umbrales sin calibrar" o "modelo no disponible") | HTML |
| `GET /topics/{id}/signals?status=proposed\|accepted\|discarded\|review` | Lista de señales con credibilidad, orígenes independientes, marca de posible señal débil y evidencias | HTML |
| `GET /signals/{id}` | Detalle: justificación, evidencias (con marca de no revisada), credibilidad y fiabilidad por separado | HTML |
| `POST /signals/{id}/accept` | Acepta (y opcionalmente corrige credibilidad, con `credibility_justification` si la cambia) | fragmento HTMX; `422` si cambia la credibilidad sin justificación |
| `POST /signals/{id}/credibility` | Corrige la credibilidad de una señal aceptada: `credibility` y `credibility_justification` obligatorias (FR-017b) | fragmento HTMX; `422` sin justificación, fuera de 1–6 o si la señal no está aceptada |
| `POST /signals/{id}/discard` | Descarta | fragmento HTMX |
| `POST /signals/{id}/review` | Revisa evidencia nueva: `confirm` (marca evidencias como revisadas, puede corregir credibilidad con justificación, FR-017b) o `discard` | fragmento HTMX |
| `GET /topics/{id}/documents` | Documentos recogidos del tema (para crear señales) | HTML |
| `POST /topics/{id}/signals` | Crea señal del analista con ≥ 1 documento del tema, justificación, STEEP+ y credibilidad | `303`; `422` sin documento o sin justificación |

## Drivers y escenarios (Historias 3 y 4)

| Método y ruta | Qué hace | Resultado |
|---|---|---|
| `POST /topics/{id}/drivers/propose` | Pide propuestas de drivers al modelo a partir de señales aceptadas | `303`; `422` si no hay señales aceptadas; `503` si falla el modelo |
| `GET /topics/{id}/drivers` | Lista y edición | HTML |
| `POST /drivers/{id}` | Edita (impacto e incertidumbre 1–5 con justificación) | fragmento |
| `POST /drivers/{id}/validate`, `POST /drivers/{id}/reject` | Cambia estado | fragmento |
| `POST /topics/{id}/scenario-sets` | Crea conjunto: pregunta focal, horizonte, dos drivers validados y sus cuatro polos | `303`; `422` si falta un polo; incluye aviso de correlación si aplica |
| `POST /scenario-sets/{id}` | Corrige la pregunta focal y los cuatro polos de un conjunto en borrador (en una traducción, también los nombres de los ejes); mantiene los escenarios | `303`; `422` si falta la pregunta o un polo, o si el conjunto está validado |
| `POST /scenario-sets/{id}/generate` | Genera los 4 escenarios propuestos (sin plausibilidad) | `303`; `503` si falla el modelo; `422` si el conjunto ya tiene escenarios o está validado |
| `GET /scenario-sets/{id}` | Vista 2×2 | HTML |
| `POST /scenarios/{id}` | Edita nombre, narrativa, lógica, implicaciones, plausibilidad (`low`, `medium`, `high` o vacía) + justificación | fragmento; `422` si plausibilidad sin justificación, si falta nombre, narrativa o lógica, o si el conjunto está validado |
| `POST /scenarios/{id}/assumptions`, `POST /scenarios/{id}/signposts` | Añade supuesto (texto y confianza) o indicador (observable, umbral y fuente de seguimiento) | fragmento; `422` si falta algún campo |
| `DELETE /assumptions/{id}`, `DELETE /signposts/{id}` | Elimina (token CSRF en la cabecera) | fragmento; `422` si es el último supuesto o indicador del escenario (FR-023) |
| `POST /signposts/{id}/key` | Marca (`key` no vacío) o desmarca un indicador como clave (va al cuerpo del informe) | fragmento del escenario; `422` si el conjunto está validado |
| `POST /scenario-sets/{id}/translations` | Propone con el modelo (`translate_scenarios`) la traducción de un conjunto validado al idioma `language`, como conjunto nuevo en borrador que el analista edita y valida con las rutas de cualquier conjunto | `303` a la traducción; `422` sin llamar al modelo si el conjunto no está validado, es una traducción, ya está en ese idioma o ya tiene esa traducción; `503` si falla el modelo o la respuesta no corresponde al original |
| `POST /scenario-sets/{id}/validate` | Valida el conjunto; validado, ya no se modifica | `303`; `422` si algún escenario no cumple FR-023/FR-025, indicando qué le falta a cada uno |

## Informes (Historia 5)

| Método y ruta | Qué hace | Resultado |
|---|---|---|
| `POST /topics/{id}/reports` | Genera informe: idioma, conjunto de escenarios validado, fecha de corte opcional | `303` a `/reports/{id}` (estado `verified` o `blocked`); `422` si no hay evidencia anterior a la fecha de corte; `503` si falla el modelo |
| `GET /reports/{id}` | Vista con afirmaciones por sección, tipo, confianza, autoría, citas, resultado de verificación y avisos | HTML |
| `GET /documents/{id}?for_report={report_id}` | Documento con sus frases numeradas e identificadores para copiar (solo documentos del tema, recogidos antes de la fecha de corte y sin evidencia pendiente de revisión) | HTML; `404` con el motivo si no se puede citar |
| `POST /claims/{id}` | Edita texto, tipo, confianza o citas (campo `citations`: una cita por línea o separadas por `;`, identificadores de frase `D{doc}.S{n}` separados por espacios o comas; el servidor copia el texto) → re-verifica | fragmento con resultado (HTMX) o `303`; `422` si es juicio sin confianza |
| `DELETE /claims/{id}` | Elimina (lógico) → re-verifica | fragmento |
| `POST /reports/{id}/claims` | Añade afirmación del analista con citas por identificador de frase → re-verifica | fragmento; `422` si es juicio sin confianza |

Ninguna ruta acepta texto de cita: un campo `quote` en la petición se ignora. Una petición con
identificadores de frase inexistentes o de otro documento se acepta como edición y deja el
informe en `blocked` con el fallo visible (así lo prueba el test de integración del escenario
de cita inválida).
| `GET /reports/{id}/snapshot` | Muestra la instantánea | HTML |
| `GET /reports/{id}/export.md` | Exporta Markdown (re-verifica) | `200 text/markdown`; `409` si el informe no está verificado |
| `GET /reports/{id}/export.pdf` | Exporta PDF (re-verifica) | `200 application/pdf`; `409` si no está verificado |

## Registro de uso de modelos

| Método y ruta | Qué hace |
|---|---|
| `GET /model-calls` | Lista de llamadas: proveedor, modelo, propósito, tokens, coste estimado, elemento, resultado |
