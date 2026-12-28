# Quickstart: ejecutar el ciclo completo en Windows

Guía para una persona sin experiencia técnica. Lleva de un ordenador con Windows 11 a un
informe trazable del tema "Nuevo Programa Marco europeo", el mejor para validar la
trazabilidad porque casi todo procede de fuentes oficiales.

Sirve también como prueba de aceptación manual de la funcionalidad (Paso 8 de la guía y
principio II). Lo que se debe ver en cada paso está en **Resultado esperado**.

## 0. Requisitos (una sola vez)

1. **Docker Desktop** para Windows, con WSL 2 (el instalador lo propone). Ábrelo y espera a que
   diga "Engine running".
2. **Git** para Windows.
3. **Una clave de la API de Anthropic**: entra en la Consola de Claude
   (console.anthropic.com), crea una clave en "API keys" y guárdala. La aplicación corre dentro
   de un contenedor, así que necesita la clave como variable de entorno; el inicio de sesión
   `ant auth login` de tu equipo no llega al contenedor.

## 1. Descargar y configurar

En PowerShell:

```powershell
cd C:\Users\User\Desktop\IA
git clone https://github.com/<tu-usuario>/atalaya-v2.git   # si aún no lo tienes
cd atalaya-v2
Copy-Item .env.example .env
notepad .env
```

En `.env` rellena solo `ANTHROPIC_API_KEY=` con tu clave y guarda. El resto de valores ya
vienen con un valor por defecto. El modelo se elige por propósito y se puede cambiar:

| Variable | Por defecto |
|---|---|
| `ATALAYA_LLM_MODEL_SIGNALS` | `claude-sonnet-5-5` |
| `ATALAYA_LLM_MODEL_DRIVERS` | `claude-opus-5-5` |
| `ATALAYA_LLM_MODEL_SCENARIOS` | `claude-opus-5-5` |
| `ATALAYA_LLM_MODEL_REPORT` | `claude-opus-5-5` |

**Resultado esperado**: `git status` no muestra `.env` (está ignorado y nunca se sube).

## 2. Arrancar

```powershell
docker compose up -d --build
docker compose ps
```

La primera vez tarda varios minutos (descarga PostgreSQL, instala dependencias y el modelo de
embeddings). Las migraciones de la base de datos se aplican solas al arrancar.

**Resultado esperado**: `app` y `db` aparecen como `running (healthy)`. Abre
<http://127.0.0.1:8000/health> en el navegador y verás `{"status":"ok","db":"ok"}`.

## 3. Comprobar que solo funciona en tu ordenador (FR-037)

```powershell
# Debe responder:
Invoke-WebRequest http://127.0.0.1:8000/health -UseBasicParsing | Select-Object StatusCode
# Averigua la IP de tu equipo en la red (por ejemplo 192.168.1.40) y prueba con ella:
(Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -notlike '127.*' -and $_.PrefixOrigin -ne 'WellKnown' }).IPAddress
Invoke-WebRequest http://<esa-IP>:8000/health -UseBasicParsing -TimeoutSec 5
```

**Resultado esperado**: la primera devuelve `200`; la segunda falla con error de conexión.

## 4. Crear el tema (Historia 1)

1. Abre <http://127.0.0.1:8000> y pulsa "Nuevo tema".
2. Rellena:
   - Nombre: `Nuevo Programa Marco europeo`.
   - Descripción: `Negociación y diseño del programa marco de I+D+i de la UE posterior a
     Horizonte Europa`.
   - Palabras clave ES: `Programa Marco`, `FP10`, `Horizonte Europa`, `I+D+i`.
   - Palabras clave EN: `Framework Programme`, `FP10`, `Horizon Europe`,
     `European Competitiveness Fund`.
   - Regiones: `UE`. Horizonte: `2034`. Periodo inicial: deja `30`.
3. Añade de 3 a 6 fuentes con canal RSS o API, tomadas de la tabla de fuentes piloto
   verificadas de abajo. Para cada una: idioma, licencia (o "desconocida"), fiabilidad (A–F) y
   la casilla de que has revisado sus condiciones de uso.

### Fuentes piloto verificadas

La primera tarea de implementación (research §19) comprueba que cada tema piloto tiene al menos
3 fuentes públicas con RSS o API, con robots.txt y condiciones de uso compatibles, y rellena
esta tabla. Si algún tema no llega a 3, la implementación se detiene y se consulta al usuario.

Comprobación del 2026-12-20 (T001). "Canal": el canal respondió y tenía elementos de los
últimos días. "robots.txt": resultado de `urllib.robotparser` con el User-Agent de Atalaya.
"Condiciones": lectura del aviso legal; "sin leer" significa que la página bloquea el acceso
automático y hay que revisarla en el navegador.

| Tema | Fuente | Canal (RSS/API) y URL | Idioma | Licencia | robots.txt | Condiciones de uso |
|---|---|---|---|---|---|---|
| Programa Marco | Comisión Europea, noticias de I+D e innovación | RSS `https://research-and-innovation.ec.europa.eu/node/2/rss_en` | en | CC BY 4.0 | Permitido | Válidas: reutilización con atribución; ninguna cláusula contra la recogida automática |
| Programa Marco | Parlamento Europeo, notas de prensa | RSS `https://www.europarl.europa.eu/rss/doc/press-releases/en.xml` | en | Reutilización autorizada citando la fuente | Permitido | Válidas (revisadas por el analista en el navegador): reutilización citando la fuente y, en reproducción parcial, con enlace a la página original |
| Programa Marco | Parlamento Europeo, comisión ITRE | RSS `https://www.europarl.europa.eu/rss/committee/itre/en.xml` | en | Reutilización autorizada citando la fuente | Permitido | Válidas (mismo aviso legal) |
| Programa Marco | European University Association (EUA) | RSS `https://www.eua.eu/?format=feed&type=rss` | en | Uso no comercial citando "© European University Association" | Permitido | Válidas: uso y copia solo con fines no comerciales y citando la fuente; nada sobre recogida automática. Si Atalaya pasa a uso comercial, revisar |
| Programa Marco | EARTO | RSS `https://www.earto.eu/feed/` | en | Desconocida (© en el pie) | Permitido | No publica condiciones de uso; no consta ninguna prohibición. Uso local y privado; solo citas breves con enlace; revisar en la funcionalidad 002 |
| IA en la administración pública | Comisión Europea, estrategia digital | RSS `https://digital-strategy.ec.europa.eu/en/rss.xml` | en | CC BY 4.0 | Permitido | Válidas (mismo aviso legal de la Comisión) |
| IA en la administración pública | GOV.UK, noticias (búsqueda "artificial intelligence") | Atom `https://www.gov.uk/search/news-and-communications.atom?keywords=artificial+intelligence` | en | OGL v3.0 | Permitido | Válidas: OGL; GOV.UK ofrece sus feeds para que otras aplicaciones los usen |
| IA en la administración pública | Federal Register (EE. UU.), búsqueda "artificial intelligence" | API JSON `https://www.federalregister.gov/api/v1/documents.json` | en | Dominio público (documentos del Gobierno federal) | Permitido | Válidas (decisión del analista): API pública documentada. Se usa solo la API, nunca las páginas web |
| EE. UU.–Cuba | Federal Register (EE. UU.), búsqueda "Cuba" | API JSON `https://www.federalregister.gov/api/v1/documents.json` | en | Dominio público (documentos del Gobierno federal) | Permitido | Válidas (igual que arriba; solo la API) |
| EE. UU.–Cuba | Granma | RSS `https://www.granma.cu/feed` | es | Desconocida (© en el pie) | Permitido | No publica condiciones de uso; no consta ninguna prohibición. Uso local y privado; solo citas breves con enlace; revisar en la funcionalidad 002 |
| EE. UU.–Cuba | 14ymedio | RSS `https://www.14ymedio.com/rss/` | es | Derechos reservados | Permitido | Válidas: permite copiar y almacenar para uso personal y privado y reconoce el derecho de cita con fuente y autor; prohíbe distribuir o transformar; nada sobre recogida automática |
| EE. UU.–Cuba | CiberCuba | RSS `https://www.cibercuba.com/rss.xml` | es | Desconocida (© en el pie) | Permitido | No publica condiciones de uso; no consta ninguna prohibición. Uso local y privado; solo citas breves con enlace; revisar en la funcionalidad 002 |

Reserva: Prensa Latina (RSS `https://www.prensa-latina.cu/feed/`, es, "Todos los derechos
reservados", robots.txt permitido, sin condiciones publicadas). No se usa para no duplicar la
voz oficial cubana, que ya aporta Granma.

Notas:

- EUA y EARTO publican poco (el último elemento de EUA es de junio de 2026 y el de EARTO de
  agosto de 2026): aportan diversidad, no volumen.
- Fuentes por tema: Programa Marco 5, IA en la administración pública 3, EE. UU.–Cuba 4.
- Federal Register: la URL del canal pide los campos `title`, `abstract`, `html_url`,
  `publication_date` y `raw_text_url` (`&fields%5B%5D=...`) y el mapeo incluye
  `"full_text_url": "raw_text_url"`, de modo que se guarda el texto completo del documento y no
  el resumen.

Descartadas: Consejo de la UE (su robots.txt responde 403, research §4); LERU (sin feed);
Horizonte Europa España, CDTI (su feed general no publica desde 2022 y sus fechas no siguen el
formato RSS); CORDIS, Science|Business, OCDE, Research Professional, Joinup, datos.gob.es y
digital.gob.es (sin feed accesible); State Department (403); OFAC (feed abandonado desde 2023);
Cubadebate (no responde a tiempo).

**Resultado esperado**: el tema aparece en la lista. Si intentas guardarlo con 2 fuentes, el
sistema lo impide y explica por qué.

## 5. Recoger y calibrar (solo la primera vez)

Los umbrales que deciden si dos documentos tratan el mismo hecho o vienen del mismo origen no
tienen un valor fijado de antemano: se calibran con tu criterio (research §18).

1. Crea también los otros dos temas piloto con sus fuentes verificadas y pulsa "Recoger ahora"
   en los tres.

   **Resultado esperado**: los documentos se guardan, pero la recogida indica "umbrales sin
   calibrar" y no propone señales.

2. Prepara los pares para etiquetar:

   ```powershell
   docker compose run --rm app atalaya calibrate sample
   ```

3. Abre el CSV de `calibration/` con Excel. En cada fila (unas 90) decide:
   - `mismo_hecho`: `sí` o `no`;
   - `origen`: `mismo`, `independiente` o `no_se_sabe`.
   Guarda el archivo en formato CSV.
4. Calcula los umbrales:

   ```powershell
   docker compose run --rm app atalaya calibrate fit calibration\pares-AAAA-MM-DD.csv
   ```

   **Resultado esperado**: se crea `config/thresholds.toml` y un informe con los valores y su
   precisión. Copia los valores en la tabla "Resultados de la calibración" de research.md.

## 6. Recoger y validar señales (Historia 2)

1. En el tema del Programa Marco, pulsa "Recoger ahora". Ya con los umbrales calibrados, esta
   recogida propone señales también a partir de los documentos guardados en el paso 5 que aún
   no tenían señal.
2. Abre el resultado de la recogida.

**Resultado esperado**: por fuente ves guardados, descartados por no relevantes, duplicados y
bloqueados por robots.txt; como mucho 10 señales propuestas, de las que hasta 2 llevan la marca
"posible señal débil". Cada señal muestra credibilidad (1–6) separada de la fiabilidad de la
fuente (A–F), cuántos orígenes independientes la apoyan y enlaces a sus documentos.

3. Acepta las señales que tengan sentido (al menos 5) y descarta el resto.
4. Opcional: en "Documentos", crea una señal propia a partir de un documento.

## 7. Drivers e incertidumbres (Historia 3)

1. Pulsa "Proponer drivers".
2. Revisa impacto e incertidumbre (1–5) y sus justificaciones; edita lo necesario y valida.
3. Crea el conjunto de escenarios: pregunta focal (por ejemplo, `¿Qué peso tendrá la
   investigación colaborativa en el próximo programa marco en 2034?`), horizonte `2034`, dos
   drivers validados y sus dos polos (por ejemplo, presupuesto "recortado" / "ampliado" e
   integración con el fondo de competitividad "separado" / "integrado").

**Resultado esperado**: si los dos drivers comparten más de la mitad de sus señales, aparece un
aviso, pero puedes continuar.

## 8. Escenarios (Historia 4)

1. Pulsa "Generar escenarios".
2. Para cada uno de los cuatro: revisa narrativa, supuestos e indicadores, y asigna
   plausibilidad (baja/media/alta) con una justificación.
3. Valida el conjunto.

**Resultado esperado**: el sistema no deja validar un escenario sin supuesto, sin indicador o
con plausibilidad sin justificar.

## 9. Informe (Historia 5)

1. Pulsa "Generar informe", elige `Español` y deja la fecha de corte por defecto.
2. Revisa el informe.

**Resultado esperado**: muestra la fecha de corte; cada hecho o tendencia tiene citas literales
en el idioma de la fuente que enlazan al documento; los juicios aparecen marcados con su
confianza; el estado es "verificado". Si alguna cita falla, el estado es "bloqueado" y se ve
qué afirmación falla y por qué.

3. Prueba la comprobación: edita un hecho y quítale todas sus citas. El informe pasa a
   "bloqueado" y dice que ese hecho no tiene evidencia. Vuelve a añadir una cita eligiendo una
   o varias frases en la vista del documento y el informe vuelve a "verificado". Fíjate en que
   no escribes la cita: el sistema copia el texto exacto de las frases que eliges.
4. Añade un juicio propio con confianza "media" y un hecho propio con una cita elegida por
   frases.
5. Exporta a Markdown y a PDF y abre los dos.
6. Abre "Instantánea".

**Resultado esperado**: los dos archivos tienen el mismo contenido, las mismas citas y la misma
fecha de corte; tus afirmaciones aparecen marcadas como del analista; la instantánea muestra
los elementos usados, la fecha de corte, el proveedor y el modelo y el esfuerzo de cada
propósito (señales, drivers, escenarios, informe).

## 10. Coste y registro

Abre "Uso de modelos".

**Resultado esperado**: cada llamada aparece con proveedor, modelo, propósito, tokens y coste
estimado.

## 11. Tests automáticos

```powershell
docker compose run --rm app pytest -q
docker compose run --rm app ruff check .
docker compose run --rm app mypy src
```

**Resultado esperado**: todo en verde. Pega la salida real en el cierre de la funcionalidad
(skill `atalaya-verificacion`).

## Parar

```powershell
docker compose down          # para la aplicación; los datos se conservan
```

## Si algo falla

| Síntoma | Qué hacer |
|---|---|
| `docker compose up` dice que el puerto 8000 está ocupado | Cambia `ATALAYA_PORT` en `.env` y usa ese puerto en las URL |
| Al proponer señales o generar el informe aparece "Modelo no disponible" | Revisa `ANTHROPIC_API_KEY` en `.env` y tu saldo en la Consola; `docker compose up -d` tras cambiar `.env` |
| La recogida dice "umbrales sin calibrar" | Haz el paso 5 (calibración); hasta entonces se guardan documentos pero no se proponen señales |
| Una fuente aparece como "degradada" | Ha fallado 3 recogidas seguidas; revisa su URL de canal. Se sigue intentando sola |
| `app` no llega a `healthy` | `docker compose logs app` y busca el error |
