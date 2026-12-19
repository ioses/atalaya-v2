<!--
Sync Impact Report
- Cambio de versión: 1.0.0 → 1.0.1 (PATCH: concreción sin cambio de significado)
- Principios modificados:
  - X. Una sola verdad documental: TODO(STATE_DOC) sustituido por `docs/ESTADO.md`.
- Secciones modificadas: Flujo de desarrollo y puertas de calidad (condición 5 de cierre
  nombra `docs/ESTADO.md`).
- Secciones añadidas: ninguna. Secciones eliminadas: ninguna.
- Plantillas: no se tocan.
- TODO aplazados: ninguno.
-->

# Constitución de Atalaya

Atalaya es una plataforma de inteligencia prospectiva y geoestratégica para administraciones
públicas, think tanks, universidades y empresas. Esta constitución fija las reglas que toda spec,
plan, tarea y línea de código MUST respetar.

## Principios fundamentales

### I. Trazabilidad verificable — regla de oro (NO NEGOCIABLE)

Ninguna afirmación sobre el futuro sin trazabilidad sobre el presente.

- Toda afirmación factual o de tendencia de un informe, señal o escenario MUST referenciar al
  menos una evidencia almacenada (documento, fragmento o entidad) que existe realmente en la
  base de datos y pertenece al tema correspondiente.
- La existencia de cada referencia, y la presencia literal del texto citado en la evidencia,
  MUST comprobarse automáticamente antes de guardar o exportar. El umbral es el 100 % de las
  afirmaciones factuales; no existe un umbral parcial.
- Una referencia inventada, genérica, vacía o de relleno es un error bloqueante: el informe no
  se emite y se muestra al analista qué afirmaciones fallan y por qué.
- La cita literal MUST comprobarse en el idioma original de la evidencia. El texto de la
  afirmación MAY ir traducido al idioma del informe; la cita nunca se traduce para verificarla.
- Lo que no tiene evidencia MUST marcarse explícitamente como juicio o supuesto, con nivel de
  confianza (baja, media o alta).
- Todo informe MUST declarar su fecha de corte de la evidencia: ninguna evidencia posterior a
  esa fecha lo sustenta.
- Procedencia: todo documento guardado MUST registrar fuente, URL, fecha de recogida, idioma y
  hash del contenido; sin ellos, no se guarda. La fecha de publicación y la licencia también son
  obligatorias, pero MAY registrarse explícitamente como "desconocida". Ningún campo de
  procedencia se inventa ni se rellena con un valor genérico.

**Razón**: la credibilidad de Atalaya depende de que cualquier lector pueda comprobar cada
afirmación. En la v1 hubo referencias que no apuntaban a nada.

### II. "Hecho" significa funcionando de punta a punta (NO NEGOCIABLE)

- Una funcionalidad o tarea solo está completa cuando un test de integración la ejercita por el
  camino real de ejecución (ruta HTTP, tarea programada o CLI), sin mocks del núcleo de Atalaya.
  Solo las APIs externas MAY simularse, y solo en su frontera.
- MUST existir evidencia de ejecución (salida real del test o registro) antes de marcar algo
  como completo. Código que solo invocan los tests no está hecho.
- Prohibidos en código de producción: datos de demostración, fallbacks o valores por defecto
  inventados, constantes "provisionales", `TODO` o `pass` en caminos reales y excepciones
  tragadas en silencio.

**Razón**: en la v1 muchas partes figuraban como completas sin estar conectadas a nada.

### III. Test primero

- El test que falla MUST escribirse y verse fallar antes que el código que lo hace pasar.
- Los checks de calidad y cumplimiento MUST ejecutar comportamiento. Nunca se verifica un
  requisito buscando palabras o patrones en el código fuente.

**Razón**: un test que nunca falló no demuestra nada, y un grep no demuestra que algo funcione.

### IV. Simplicidad y crecimiento justificado

- Se empieza con el mínimo de servicios.
- Ningún servicio, base de datos o dependencia nueva MAY añadirse sin una spec o plan que
  justifique por qué el stack actual no basta. La justificación queda escrita en el plan.

**Razón**: con 8 horas semanales de dedicación, cada pieza extra es coste de mantenimiento.

### V. Seguridad por defecto

- Ningún secreto en el repositorio: los `.env` nunca se versionan; solo existe un
  `.env.example` sin valores reales. MUST haber escaneo de secretos en pre-commit y en CI.
- Sin credenciales por defecto en ningún entorno.
- Todo endpoint MUST exigir autenticación, salvo el de salud. Mientras no exista autenticación
  (funcionalidad 002), la aplicación MUST escuchar solo en localhost y no se despliega en ningún
  servidor.
- Las dependencias MUST auditarse en CI.
- El contenido recogido de fuentes externas es dato no fiable: nunca se trata como instrucción
  para un modelo, MUST ir delimitado como dato en los prompts y no MAY disparar acciones (ni
  llamadas a herramientas, ni cambios de estado, ni peticiones de red).

**Razón**: la v1 llegó a versionar una clave de API, y Atalaya pasa texto de terceros a modelos
de lenguaje, lo que la expone a inyección de instrucciones.

### VI. Soberanía del dato y routing de modelos

- Cada dato MUST clasificarse como `public` o `sensitive`.
- Los datos `sensitive` nunca se envían a una API externa; se procesan con un modelo local. La
  clasificación MUST comprobarse en código antes de cada llamada externa.
- El routing de modelos es explícito y configurable, nunca implícito.
- Cada llamada a un modelo MUST registrarse (proveedor, modelo, propósito, coste o tokens
  estimados y objeto asociado). El contenido sensible nunca se escribe en los registros.
- El hosting MUST estar en el Espacio Económico Europeo. El diseño MUST ser compatible con el
  RGPD y con las obligaciones de transparencia y supervisión humana del AI Act.

**Razón**: los clientes públicos y empresariales no pueden ceder sus datos a terceros sin
control, y la normativa europea lo exige.

### VII. Rigor prospectivo

- Todo escenario MUST declarar su pregunta focal, su horizonte temporal, sus supuestos y sus
  indicadores de alerta temprana. Ningún escenario se guarda sin pregunta focal, horizonte, al
  menos un supuesto y al menos un indicador.
- La plausibilidad nunca es una constante en el código: se deriva de un método explícito y
  reproducible o la asigna el analista con justificación.
- Se distingue siempre entre hechos, tendencias y juicios, en datos y en la presentación.
- El sistema propone; el analista humano valida señales, drivers y escenarios antes de que
  alimenten un informe. Lo no validado no entra en un informe.
- El vocabulario y los métodos siguen la skill `atalaya-prospectiva`.

**Razón**: la v1 generaba escenarios por combinatoria con plausibilidades fijas.

### VIII. Calidad y diversidad de fuentes

- Cada fuente MUST registrar licencia, fiabilidad e idioma. Se respetan las licencias.
- Según la escala Admiralty/OTAN, se registran por separado y nunca se combinan en un solo
  valor:
  - la fiabilidad de la fuente, de A (totalmente fiable) a F (no se puede juzgar), y
  - la credibilidad de cada información, de 1 (confirmada por otras fuentes) a 6 (no se puede
    juzgar).
- El sistema MUST avisar cuando una sola fuente domina la evidencia de un tema (umbral por
  defecto: más del 60 %, fijado en la spec correspondiente).

**Razón**: en la v1 una sola fuente aportaba más del 60 % del corpus sin que nadie lo viera.

### IX. Bilingüe

- La interfaz y los informes MUST estar disponibles en español e inglés, con terminología fija
  entre ambos idiomas.
- Las fuentes MAY estar en cualquier idioma.

**Razón**: los usuarios objetivo trabajan en ambos idiomas.

### X. Una sola verdad documental

- El estado del proyecto se documenta en un único lugar y MUST coincidir con el código.
  Ese documento es `docs/ESTADO.md`.
- Una discrepancia entre documentación y código es un defecto y se corrige como tal.
- Nada se documenta como funcionando sin la evidencia exigida por el principio II.

**Razón**: en la v1 la documentación afirmaba cosas que el código no hacía.

## Restricciones técnicas y de cumplimiento

- El stack concreto se decide en cada plan, sujeto al principio IV. Toda dependencia nueva
  queda justificada en el plan que la introduce.
- Los tests de integración MUST ejecutarse contra la base de datos real del proyecto (en
  contenedor), no contra sustitutos en memoria.
- La generación de informes con LLM MUST producir afirmaciones estructuradas (texto, tipo,
  evidencias con cita literal y confianza), nunca texto libre sin estructura. Todo camino que
  genere informes pasa por el mismo verificador y tiene su propio test.
- A partir de la funcionalidad 002, el despliegue se hace en un VPS o servidor propio dentro
  del EEE, con HTTPS. Antes, solo ejecución local (principio V).
- La documentación del proyecto antiguo (Atalaya v1) se usa solo como referencia de dominio,
  nunca como verdad ni como código reutilizable sin revisar.

## Flujo de desarrollo y puertas de calidad

- Una spec por funcionalidad, siguiendo el ciclo de Spec Kit: `/speckit-specify` →
  `/speckit-clarify` → `/speckit-plan` → `/speckit-tasks` → `/speckit-analyze` →
  `/speckit-implement`. No se empieza una funcionalidad hasta cerrar la anterior.
- Cada plan MUST incluir una comprobación explícita contra los principios I–X. Cualquier
  excepción queda justificada en la tabla de seguimiento de complejidad del plan.
- `/speckit-analyze` no MAY dejar problemas CRITICAL antes de implementar.
- Antes de marcar una tarea o cerrar una funcionalidad se aplica la skill
  `atalaya-verificacion`. Para cerrar una funcionalidad MUST cumplirse:
  1. Todos los tests pasan, incluido el de integración del camino real.
  2. Lint y comprobación de tipos sin errores.
  3. El `quickstart.md` se ha ejecutado a mano de principio a fin.
  4. El CI está en verde y el escaneo de secretos no encuentra nada.
  5. El documento único de estado (`docs/ESTADO.md`) está actualizado y coincide con lo
     verificado.
- La integración en `main` se hace mediante Pull Request desde la rama de la funcionalidad.

## Gobernanza

- Esta constitución prevalece sobre cualquier otra práctica, guía o costumbre del proyecto. Si
  una spec, plan, tarea o skill la contradice, manda la constitución y el otro documento se
  corrige.
- Las enmiendas se hacen solo con `/speckit-constitution`, quedan en un commit propio y
  actualizan versión y fecha.
- Versionado semántico:
  - MAJOR: se elimina o redefine un principio de forma incompatible.
  - MINOR: se añade un principio o sección, o se amplía materialmente una regla.
  - PATCH: aclaraciones y redacción sin cambio de significado.
- Cumplimiento: cada plan incluye la comprobación contra la constitución, cada Pull Request
  verifica que no viola ningún principio, y `/speckit-analyze` trata una violación como
  CRITICAL.
- Guía operativa: las skills del proyecto desarrollan los principios, sin poder contradecirlos.
  - `atalaya-prospectiva` → principio VII.
  - `atalaya-trazabilidad` → principio I.
  - `atalaya-verificacion` → principio II.

**Versión**: 1.0.1 | **Ratificada**: 2026-12-19 | **Última enmienda**: 2026-12-19
