---
name: atalaya-prospectiva
description: Conocimiento de prospectiva para Atalaya. Úsala al especificar, planificar o programar cualquier cosa sobre señales débiles, drivers, tendencias, incertidumbres, escenarios, indicadores de alerta temprana o informes prospectivos.
---

# Prospectiva en Atalaya

## Vocabulario (úsalo igual en código, interfaz y documentos)
- **Señal (débil)**: hecho o novedad observado hoy que puede anticipar un cambio. Siempre tiene evidencia y fecha. No es una tendencia.
- **Tendencia**: dirección de cambio ya observable y sostenida en el tiempo.
- **Megatendencia / elemento predeterminado**: alto impacto y baja incertidumbre. Aparece en todos los escenarios; nunca es un eje.
- **Driver (fuerza de cambio)**: fuerza con dirección que mueve el sistema. Se puntúa en `impacto` (1–5) e `incertidumbre` (1–5), escala ordinal de la spec 001 (FR-018), cada valor con justificación y con las señales que lo apoyan. Si esta skill y la spec discrepan, manda la spec.
- **Incertidumbre crítica**: driver con alto impacto y alta incertidumbre. Es candidata a eje de escenarios.
- **Comodín (wild card)**: baja probabilidad y altísimo impacto. Se registra aparte.
- **Supuesto**: afirmación que el escenario da por cierta sin evidencia completa. Siempre explícito y con confianza.
- **Indicador de alerta temprana (signpost)**: observable medible que, si se cumple, indica que nos movemos hacia un escenario concreto. Tiene umbral y fuente de seguimiento.

## Ciclo (OCDE / Centro de Competencia en Prospectiva de la UE)
Sense (exploración del entorno, señales) → Analyze (STEEP+, impacto × incertidumbre) → Synthesize (escenarios) → Act (implicaciones, indicadores, recomendaciones).

## Clasificación STEEP+
Social, Tecnológica, Económica, Ambiental (Environmental), Política, más Legal/Regulatoria y Seguridad/Defensa. Una señal puede tener una dimensión principal y otras secundarias. En caso de empate, no se fuerza una dimensión: se deja para revisión del analista.

## Reglas de método
1. **2×2**: los ejes son las dos incertidumbres críticas **menos correlacionadas** entre sí. Si correlacionan, los cuatro escenarios se colapsan en dos; avisa al analista.
2. Cada escenario tiene: nombre evocador, narrativa, lógica (por qué ocurre), supuestos, indicadores de alerta temprana, señales de apoyo e implicaciones.
3. **La plausibilidad nunca es una constante en el código.** La asigna el analista con justificación o se deriva de un método explícito (consistencia CIB, simulación con semilla registrada).
4. **Morfológico / CIB** (fases futuras): genera configuraciones y **descarta las inconsistentes** con la matriz de impactos cruzados. Un morfológico sin filtro de consistencia no es un método válido.
5. **Three Horizons**: H1 sistema actual en declive; H3 sistema futuro emergente; H2 transición. Asigna las señales a un horizonte.
6. **Backcasting**: parte de un futuro deseado y deriva hacia atrás hitos y condiciones.
7. El humano decide: el sistema **propone** señales, drivers y escenarios; el analista **valida**. Lo no validado no entra en un informe.

## Informes prospectivos
- Estructura: resumen ejecutivo, situación actual (hechos), señales clave, drivers, escenarios, implicaciones, indicadores que vigilar, nota metodológica y fuentes.
- Distingue visualmente **hechos** (con cita), **tendencias** (con evidencia agregada) y **juicios** (con confianza: baja, media o alta).
- Usa lenguaje de probabilidad calibrado y coherente ("probable", "posible", "improbable"), nunca certezas sobre el futuro.
- Bilingüe ES/EN: los términos de esta skill tienen equivalente fijo (señal/signal, driver/driver, supuesto/assumption, indicador de alerta temprana/signpost).

## Errores que Atalaya v1 cometió (no repetir)
- Escenarios generados por combinatoria con plausibilidades fijas (0,5, 0,6, 0,75).
- Contratos que aceptaban una matriz de impactos cruzados que luego nadie leía.
- Clasificación STEEP que en caso de empate favorecía siempre la dimensión Tecnológica.
- Una sola fuente (GDELT) aportaba más del 60 % del corpus sin que nadie lo advirtiera.
