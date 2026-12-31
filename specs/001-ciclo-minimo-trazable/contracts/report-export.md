# Contrato: exportación de informes

Ambos formatos se generan del mismo objeto `VerifiedReport` (afirmaciones no eliminadas, citas,
metadatos) inmediatamente después de una verificación correcta. Si la verificación falla, no
se exporta (`409`).

## Estructura común (en este orden)

Cuerpo (la extensión objetivo de FR-026 mide solo el cuerpo: afirmaciones fuera de la nota
metodológica, nombres de los escenarios e indicadores clave):

1. Título: nombre del tema, idioma, **fecha de corte de la evidencia** y fecha de generación.
2. Resumen ejecutivo.
3. Situación actual.
4. Señales clave.
5. Drivers.
6. Escenarios: pregunta focal, matriz 2×2 con una línea por escenario (nombre y
   plausibilidad), nombres de los ejes y las afirmaciones de la sección.
7. Implicaciones.
8. Indicadores que vigilar: los indicadores marcados como clave por el analista (por defecto,
   el primero de cada escenario; en las instantáneas sin la marca, el primero) y las
   afirmaciones de la sección.

Anexos (en el PDF empiezan en página nueva, con el título "Anexos"). Maqueta del PDF: A4, letra
de 10,5 pt, interlineado 1,3 y márgenes de 1,5–1,7 cm, para que un cuerpo de 2 000 palabras
quepa en 4 páginas (test en test_export.py):

- A. Escenarios completos: para cada escenario, narrativa, plausibilidad con justificación y
  supuestos con su confianza.
- B. Todos los indicadores: observable, umbral y dónde se sigue.
- C. Nota metodológica: método 2×2, modelo y proveedor usados, aviso de asistencia de IA y
  validación humana, fuentes degradadas, aviso de fuente dominante si lo hay, y las
  afirmaciones de la sección.
- D. Fuentes: lista de documentos citados con fuente, URL, fecha de publicación (o
  "desconocida"), fecha de recogida, licencia (o "desconocida") y fiabilidad.
- E. Notas con citas.

Los textos del analista (escenarios, indicadores) salen del conjunto en el idioma del informe:
el original o su traducción validada (FR-026a).

Marcado de cada afirmación:

- Hecho / tendencia: texto + referencias numeradas `[n]`; cada referencia muestra la cita
  literal en su idioma original y enlaza a la URL del documento.
- Juicio: prefijo "Juicio" / "Judgment" y nivel de confianza.
- Escrita por el analista: marca "(analista)" / "(analyst)".

## Markdown

- Archivo `informe-{tema}-{idioma}-{fecha}.md`, UTF-8.
- Citas como notas al final, en el anexo E: `[^n]: "cita literal" — Fuente [valoración],
  URL (recogido AAAA-MM-DD)`.

## PDF

- Archivo `informe-{tema}-{idioma}-{fecha}.pdf`, A4, generado con WeasyPrint desde la plantilla
  HTML de impresión.
- Mismos textos, citas y fecha de corte que el Markdown: un test extrae el texto del PDF y
  comprueba que todas las afirmaciones y citas del Markdown están presentes (FR-035).
