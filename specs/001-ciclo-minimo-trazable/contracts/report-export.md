# Contrato: exportación de informes

Ambos formatos se generan del mismo objeto `VerifiedReport` (afirmaciones no eliminadas, citas,
metadatos) inmediatamente después de una verificación correcta. Si la verificación falla, no
se exporta (`409`).

## Estructura común (en este orden)

1. Título: nombre del tema, idioma, **fecha de corte de la evidencia** y fecha de generación.
2. Resumen ejecutivo.
3. Situación actual.
4. Señales clave.
5. Drivers.
6. Escenarios (2×2: ejes y polos, y para cada escenario narrativa, supuestos, plausibilidad con
   justificación).
7. Implicaciones.
8. Indicadores que vigilar.
9. Nota metodológica: método 2×2, modelo y proveedor usados, aviso de asistencia de IA y
   validación humana, fuentes degradadas, aviso de fuente dominante si lo hay.
10. Fuentes: lista de documentos citados con fuente, URL, fecha de publicación (o
    "desconocida"), fecha de recogida, licencia (o "desconocida") y fiabilidad.

Marcado de cada afirmación:

- Hecho / tendencia: texto + referencias numeradas `[n]`; cada referencia muestra la cita
  literal en su idioma original y enlaza a la URL del documento.
- Juicio: prefijo "Juicio" / "Judgment" y nivel de confianza.
- Escrita por el analista: marca "(analista)" / "(analyst)".

## Markdown

- Archivo `informe-{tema}-{idioma}-{fecha}.md`, UTF-8.
- Citas como notas al final: `[^n]: "cita literal" — Fuente, URL (recogido AAAA-MM-DD)`.

## PDF

- Archivo `informe-{tema}-{idioma}-{fecha}.pdf`, A4, generado con WeasyPrint desde la plantilla
  HTML de impresión.
- Mismos textos, citas y fecha de corte que el Markdown: un test extrae el texto del PDF y
  comprueba que todas las afirmaciones y citas del Markdown están presentes (FR-035).
