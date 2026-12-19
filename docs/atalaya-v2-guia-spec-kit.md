# Atalaya v2 — Guía paso a paso con GitHub Spec Kit

Fecha: 2026-12-19

Decisiones de partida (tomadas con Iñigo):

| Tema | Decisión |
|---|---|
| Primera funcionalidad | Ciclo mínimo de punta a punta: fuentes → señales → escenario → informe trazable |
| Usuarios objetivo | Administración pública, think tanks/universidades, empresas/consultoras y uso propio |
| Modelos de IA | Híbrido configurable: Claude API para fuentes públicas e informes; modelo local (Ollama) para datos sensibles |
| Proyecto anterior | Solo los docs de dominio (D1, D4, D8) como referencia, nunca como verdad |
| Temas piloto | Los tres a la vez: IA en la administración pública · nuevo Programa Marco europeo · movimientos de EE. UU. en Cuba |
| Stack | Mínimo, que crezca solo cuando una spec lo justifique |
| Despliegue | VPS o servidor propio en Europa |
| Usuarios al inicio | Solo Iñigo, con login |
| Dedicación | 8 h/semana |
| Idiomas | Interfaz e informes en español e inglés |

---

## Paso 0 — Antes de empezar (una sola vez, unos 30 min)

**0.1 Seguridad del proyecto antiguo.** En el Atalaya anterior hay una clave de OpenAI dentro de `.env.docker`, versionada en git. Entra en la consola de OpenAI y **revócala**. Haz lo mismo con cualquier clave que reutilices. En el proyecto nuevo nunca se suben claves a git.

**0.2 Instala Spec Kit.** Abre PowerShell y ejecuta:

```powershell
uv tool install specify-cli --from git+https://github.com/github/spec-kit.git
specify check
```

`specify check` debe mostrar que detecta git y Claude Code. Para fijar una versión estable, consulta la última en https://github.com/github/spec-kit/releases y añade `@vX.Y.Z` al final de la URL.

**0.3 Crea el proyecto.**

```powershell
cd C:\Users\User\Desktop\IA
specify init atalaya-v2 --integration claude
cd atalaya-v2
```

Si tu versión da error con `--integration`, usa la sintaxis antigua: `specify init atalaya-v2 --ai claude`. Si pregunta por el tipo de scripts, elige **PowerShell**.

Esto crea:
- `.specify/memory/constitution.md`: la constitución (todavía vacía).
- `.specify/templates/`: plantillas de spec, plan y tareas.
- Los comandos `/speckit.*` para Claude Code.

**0.4 Crea el repositorio privado en GitHub** (desde la web: New repository → Private → `atalaya-v2`, sin README). Luego:

```powershell
git add .
git commit -m "chore: inicializa proyecto con Spec Kit"
git branch -M main
git remote add origin https://github.com/<tu-usuario>/atalaya-v2.git
git push -u origin main
```

A partir de aquí el código tiene copia en la nube y el CI de GitHub podrá ejecutarse. En el proyecto anterior esto nunca llegó a ocurrir.

**0.5 Copia las skills del proyecto.** Crea la carpeta `.claude/skills/` y copia dentro las tres skills de este Proyecto (`claude/skills/...`), cada una en su carpeta con su `SKILL.md`:
- `.claude/skills/atalaya-prospectiva/SKILL.md`
- `.claude/skills/atalaya-trazabilidad/SKILL.md`
- `.claude/skills/atalaya-verificacion/SKILL.md`

**0.6 Abre Claude Code** en la carpeta: `claude` en PowerShell, o abre la carpeta en VS Code con la extensión. Escribe `/speckit` y comprueba que aparecen los comandos.

---

## Paso 1 — La constitución (`/speckit.constitution`)

Se hace **una vez**. Son las reglas que todo lo demás debe respetar. Pega esto en Claude Code:

```text
/speckit.constitution Crea la constitución de Atalaya, una plataforma de inteligencia prospectiva y geoestratégica para administraciones públicas, think tanks, universidades y empresas. Escríbela en español. Principios no negociables:

I. Trazabilidad verificable (regla de oro). Ninguna afirmación sobre el futuro sin trazabilidad sobre el presente. Toda afirmación factual de un informe, señal o escenario referencia al menos una evidencia almacenada (documento, fragmento o entidad) que existe realmente en la base de datos. La existencia de cada referencia se comprueba automáticamente; una referencia inventada, genérica o de relleno es un error bloqueante. Lo que no tiene evidencia se marca explícitamente como juicio o supuesto con un nivel de confianza.

II. "Hecho" significa funcionando de punta a punta. Una funcionalidad solo está completa cuando un test de integración la ejercita por el camino real de ejecución (no con mocks del núcleo) y hay evidencia de ejecución (salida de test o registro). Prohibido marcar algo como completo sin esa evidencia. Prohibidos los datos de demostración o fallbacks inventados en código de producción.

III. Test primero. Se escribe el test que falla antes que el código. Los checks de calidad y cumplimiento ejecutan comportamiento; nunca buscan palabras en el código fuente.

IV. Simplicidad y crecimiento justificado. Se empieza con el mínimo de servicios. Ningún servicio, base de datos o dependencia nueva sin una spec que justifique por qué el stack actual no basta.

V. Seguridad por defecto. Ningún secreto en el repositorio (los .env nunca se versionan; escaneo de secretos en pre-commit y en CI). Sin credenciales por defecto en ningún entorno. Todo endpoint exige autenticación salvo el de salud. Dependencias auditadas en CI.

VI. Soberanía del dato y routing de modelos. Cada dato se clasifica como público o sensible. Los datos sensibles nunca se envían a una API externa; se procesan con un modelo local. El routing es explícito y configurable, y cada llamada a un modelo queda registrada (modelo, propósito, coste estimado, sin datos sensibles en el log). Hosting en el Espacio Económico Europeo; diseño compatible con RGPD y con las obligaciones de transparencia y supervisión humana del AI Act.

VII. Rigor prospectivo. Todo escenario declara sus supuestos y sus indicadores de alerta temprana. La plausibilidad nunca es una constante: se deriva de un método explícito o la asigna el analista con justificación. Se distingue siempre entre hechos, tendencias y juicios. El analista humano valida señales, drivers y escenarios antes de que alimenten un informe.

VIII. Calidad y diversidad de fuentes. Cada fuente registra licencia, fiabilidad e idioma. Se respetan las licencias. El sistema avisa cuando una sola fuente domina la evidencia de un tema.

IX. Bilingüe. Interfaz e informes en español e inglés; las fuentes se pueden leer en cualquier idioma.

X. Una sola verdad documental. El estado del proyecto se documenta en un único lugar y debe coincidir con el código. Si la documentación y el código discrepan, es un defecto.

Añade una sección de gobernanza: la constitución prevalece sobre cualquier otra práctica; las enmiendas se hacen con /speckit.constitution, con versión semántica y fecha; cada plan debe incluir una comprobación explícita contra estos principios.
```

**Qué hacer después:** abre `.specify/memory/constitution.md`, léela entera y corrige lo que no te convenza. Luego haz commit:
`git commit -am "docs: constitución v1.0.0"`.

---

## Paso 2 — Hoja de ruta de funcionalidades

Con 8 h/semana, cada funcionalidad debería caber en 2–4 semanas. Spec Kit trabaja **una spec por funcionalidad**. Este es el orden propuesto:

| Nº | Funcionalidad | Qué demuestra |
|---|---|---|
| **001** | **Ciclo mínimo trazable** (los tres temas) | Que la regla de oro funciona de verdad de principio a fin |
| 002 | Login seguro y despliegue en VPS europeo con HTTPS | Que funciona fuera de tu PC |
| 003 | Señales débiles mejoradas (novedad, diversidad de fuentes, alertas) e ingesta manual de documentos por URL, que pasan por las mismas reglas de procedencia y relevancia y cuentan para el aviso de fuente dominante | Calidad del radar |
| 004 | Escenarios avanzados: matriz de impactos cruzados (CIB) y morfológico con filtro de consistencia | Rigor prospectivo |
| 005 | Indicadores de alerta temprana vinculados a escenarios | El puente entre vigilancia y escenarios |
| 006 | Backtesting: ¿habría detectado Atalaya eventos ya ocurridos? | Credibilidad ante clientes |
| 007 | Datos sensibles del cliente con modelo local | Soberanía real |

Cada fila sigue el ciclo de los pasos 3 a 8. Hasta que no termine la 001, no se empieza la 002.

---

## Paso 3 — La primera spec (`/speckit.specify`)

La spec dice **qué** y **para quién**, sin tecnología. Pega:

```text
/speckit.specify Ciclo mínimo de prospectiva trazable. Un analista de prospectiva (en esta fase, un único usuario) quiere vigilar temas estratégicos y obtener, para cada uno, un escenario y un informe breve en el que cada afirmación se pueda comprobar.

Temas piloto: (1) IA en la administración pública, (2) el nuevo Programa Marco europeo de investigación e innovación, (3) movimientos de Estados Unidos respecto a Cuba.

Historias de usuario, por prioridad:

P1 — Definir un tema de vigilancia: nombre, descripción, palabras clave en español e inglés, regiones de interés, horizonte temporal (por ejemplo 2030) y un pequeño conjunto de fuentes públicas (entre 3 y 6 por tema) con su licencia y fiabilidad.

P1 — Recopilar y detectar señales: el sistema recoge periódicamente los documentos nuevos de esas fuentes, guarda el original con su procedencia (fuente, URL, fecha de publicación y de recogida) y propone señales: hechos o novedades que pueden indicar un cambio. Cada señal explica por qué se propone y enlaza a su evidencia. El analista acepta o descarta cada señal.

P2 — Identificar drivers e incertidumbres: a partir de las señales aceptadas, el sistema propone fuerzas de cambio (drivers) con impacto e incertidumbre estimados y justificados. El analista las edita y elige las dos incertidumbres críticas.

P2 — Construir un escenario 2×2: con esas dos incertidumbres se generan cuatro escenarios. Cada uno incluye narrativa, supuestos explícitos, indicadores de alerta temprana y las señales que lo apoyan. La plausibilidad la asigna el analista con una justificación; nunca hay un valor por defecto.

P3 — Generar un informe breve (2–4 páginas) en español o en inglés: situación actual, señales clave, drivers, escenarios e implicaciones. Toda afirmación factual cita su evidencia con un enlace que funciona; todo juicio aparece marcado como tal con su nivel de confianza. Exportable a PDF y Markdown.

Criterios de éxito medibles:
- El 100 % de las afirmaciones factuales de un informe enlazan a una evidencia que existe en el sistema; una comprobación automática lo verifica y bloquea el informe si falla.
- Ningún escenario se guarda sin al menos un supuesto y un indicador.
- El sistema avisa si una sola fuente aporta más del 60 % de las evidencias de un tema.
- Para cada uno de los tres temas, el ciclo completo (tema → informe) se puede ejecutar en menos de una hora de trabajo del analista.
- Repetir la generación con las mismas entradas y la misma configuración da un resultado trazable a las mismas evidencias.

Fuera de alcance en esta funcionalidad: varios usuarios u organizaciones, datos confidenciales del cliente, métodos de escenarios distintos del 2×2, alertas automáticas por correo y despliegue en servidor.
```

Spec Kit crea una rama git (por ejemplo `001-ciclo-minimo-trazable`) y un archivo `specs/001-.../spec.md`. **Léelo.** Comprueba que no hable de tecnología y que los criterios se puedan medir.

---

## Paso 4 — Aclarar (`/speckit.clarify`)

```text
/speckit.clarify
```

Claude te hará hasta unas cinco preguntas sobre puntos ambiguos (por ejemplo: cada cuánto se recogen las fuentes o qué pasa si una fuente cae). Responde con calma; tus respuestas se incorporan a la spec. Es el paso más barato para evitar errores caros.

---

## Paso 5 — El plan técnico (`/speckit.plan`)

Aquí sí entra la tecnología. Pega:

```text
/speckit.plan Stack mínimo y justificado según el principio IV:
- Backend: Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 con Alembic.
- Datos: una sola base de datos, PostgreSQL 16 con pgvector (documentos, procedencia, señales, drivers, escenarios, informes y embeddings). Nada de Neo4j, Redis, OpenSearch ni MinIO en esta funcionalidad: las relaciones de trazabilidad van en tablas relacionales.
- Recogida de fuentes: conectores sencillos (RSS/Atom y APIs públicas) con una interfaz común, ejecutados por una tarea programada dentro de la propia aplicación.
- IA: una capa de routing de modelos con interfaz única: Claude API (Anthropic) para análisis e informes de fuentes públicas y Ollama como alternativa local. Embeddings multilingües locales. Todas las llamadas quedan registradas.
- Trazabilidad: los informes se generan como lista estructurada de afirmaciones, cada una con sus referencias; un verificador comprueba que cada referencia existe en la base de datos y que el texto citado está en la evidencia, y bloquea el informe si falla.
- Interfaz: web sencilla renderizada en servidor (plantillas Jinja2 + HTMX), en español e inglés. Sin framework SPA en esta fase.
- Exportación: Markdown y PDF.
- Calidad: pytest (unitarios + integración contra PostgreSQL real en contenedor), ruff, mypy, pre-commit con escaneo de secretos (gitleaks), GitHub Actions desde el primer día.
- Entorno: Docker Compose con el mínimo de servicios (app, PostgreSQL y Ollama opcional). Secretos solo por variables de entorno; un .env.example sin valores reales.
Incluye la comprobación contra la constitución, el modelo de datos, los contratos de la API y un quickstart que permita a una persona sin experiencia ejecutar el ciclo completo con uno de los tres temas.
```

Se generan `plan.md`, `data-model.md`, `research.md`, `quickstart.md` y la carpeta `contracts/`. **Revisa sobre todo** la sección "Constitution Check" del plan: no debería violar ningún principio.

---

## Paso 6 — Tareas (`/speckit.tasks`) y análisis (`/speckit.analyze`)

```text
/speckit.tasks
```

Genera `tasks.md`: tareas numeradas, ordenadas por historia de usuario, con tests antes que código. Las marcadas con `[P]` se pueden hacer en paralelo.

```text
/speckit.analyze
```

Revisa que spec, plan y tareas sean coherentes y respeten la constitución. **Si informa de problemas CRITICAL, corrígelos antes de implementar** (pídele a Claude que los arregle en los documentos).

Haz commit de todos los documentos antes de programar.

---

## Paso 7 — Implementar (`/speckit.implement`)

```text
/speckit.implement
```

Consejos para tu ritmo de 8 h/semana:
- Pide implementar **por fases**, no todo de golpe, por ejemplo: `/speckit.implement solo la fase de Setup y la historia P1 de definir temas`.
- Al terminar cada bloque, ejecuta los tests tú mismo (`pytest`) y prueba la funcionalidad en el navegador.
- Haz commit y push al final de cada sesión de trabajo.

---

## Paso 8 — Cerrar la funcionalidad

Una funcionalidad está terminada cuando (principio II):
1. Todos los tests pasan, incluido el de integración del camino real.
2. Has ejecutado el `quickstart.md` a mano con los tres temas y has visto el informe trazable.
3. El CI de GitHub está en verde.
4. Se actualiza el único documento de estado del proyecto.

Entonces abres un Pull Request de la rama a `main`, lo fusionas y empiezas la siguiente con `/speckit.specify`.

---

## Recomendaciones de prospectiva para los tres pilotos

- **EE. UU.–Cuba:** es el que más ruido mediático tiene. Combina fuentes oficiales (comunicados y normativa estadounidenses) con medios de varias orientaciones y alguna fuente cubana o regional, para no heredar el sesgo de una sola agencia. Ejes candidatos para el 2×2: grado de presión económica estadounidense y estabilidad interna en Cuba.
- **Programa Marco europeo:** casi todo procede de fuentes oficiales de la Comisión, el Parlamento y el Consejo. Es el mejor tema para validar la trazabilidad, porque cada afirmación tiene un documento claro detrás. Ejes candidatos: presupuesto final y grado de integración con el fondo de competitividad.
- **IA en la administración pública:** mezcla regulación (AI Act), casos de uso y adopción real. Hay mucha publicidad de proveedores; marca la fiabilidad de las fuentes con cuidado. Ejes candidatos: velocidad de adopción y rigor de la supervisión regulatoria.

Los ejes son orientativos: en el sistema los elige el analista a partir de las incertidumbres que salgan de las señales reales.
