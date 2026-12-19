---
name: atalaya-trazabilidad
description: Reglas para implementar y comprobar la trazabilidad de Atalaya. Úsala al programar ingesta y procedencia, generación de informes con LLM, afirmaciones con citas o el verificador que bloquea informes sin evidencia.
---

# Trazabilidad verificable

Regla de oro: **ninguna afirmación sobre el futuro sin trazabilidad sobre el presente.**

## Procedencia obligatoria
Todo documento guardado registra como mínimo: `source_id`, `url`, `published_at`, `retrieved_at`, `language`, `license` y un hash del contenido. Si falta la fuente real, **no se guarda**: nunca se inventa una procedencia ni se pone un valor genérico.

## Afirmaciones estructuradas
El LLM nunca devuelve texto libre para un informe. Devuelve una lista de afirmaciones:

```json
{
  "text": "La Comisión propuso ...",
  "kind": "fact | trend | judgment",
  "evidence": [{"document_id": "...", "quote": "texto literal de la fuente"}],
  "confidence": "low | medium | high"
}
```

- `fact` y `trend` exigen al menos una evidencia.
- `judgment` puede no tener evidencia, pero exige `confidence` y se muestra marcado como juicio.

## El verificador (bloqueante)
Antes de guardar o exportar un informe, para cada afirmación:
1. Cada `document_id` existe en la base de datos y pertenece al tema del informe.
2. Cada `quote` aparece en el contenido del documento (coincidencia normalizada: espacios, mayúsculas y comillas).
3. No hay referencias de relleno: ids vacíos, genéricos, marcadores como `"_context"` o ids fabricados para pasar la validación.
4. El umbral es **100 % de las afirmaciones factuales verificadas**. No existe "pasa si es mayor que 0".

Si algo falla, el informe no se emite. Se muestra al analista qué afirmaciones fallan y por qué.

## Cómo se prueba (obligatorio)
- Test de integración con PostgreSQL real: se crea un documento, se genera (o se simula la salida del LLM de) un informe y se comprueba que el verificador **acepta** citas válidas y **rechaza** un id inexistente, una cita que no está en el documento y una referencia de relleno.
- El test ejercita el mismo código que usa la ruta HTTP real. Si hay dos formas de generar informes, las dos pasan por el verificador y las dos tienen test.
- Nunca se comprueba la trazabilidad buscando palabras en el código fuente.

## Soberanía
- Antes de enviar texto a una API externa se comprueba la clasificación del dato: solo `public` puede salir. `sensitive` va al modelo local.
- Se registra cada llamada a un modelo: proveedor, modelo, propósito, tokens o coste estimado y el id del informe. El contenido sensible nunca se escribe en los logs.
