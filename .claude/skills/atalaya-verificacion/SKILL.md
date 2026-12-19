---
name: atalaya-verificacion
description: Definición de "hecho" en Atalaya. Úsala antes de marcar como completada cualquier tarea de tasks.md, antes de cerrar una funcionalidad o un Pull Request, y siempre que vayas a decir que algo funciona.
---

# Verificar que algo funciona de verdad

En Atalaya v1 muchas partes se documentaron como "✅ Completas" sin estar conectadas al camino real de ejecución. Esta skill existe para que no vuelva a pasar.

## Antes de marcar una tarea `[X]` en tasks.md
1. **Camino real**: localiza la línea donde el código nuevo se invoca desde un punto de entrada real (ruta HTTP, tarea programada o CLI). Si solo lo llaman los tests, **no está hecho**.
2. **Test que falló primero**: hubo un test en rojo antes del código. Ahora está en verde.
3. **Integración**: si la tarea toca base de datos, LLM o fuentes externas, hay un test contra PostgreSQL real (las APIs externas pueden simularse en su frontera, nunca el núcleo de Atalaya).
4. **Sin atajos**: no hay datos de demostración, valores por defecto inventados, `TODO`, `pass`, constantes "provisionales" ni excepciones tragadas en silencio.
5. **Evidencia**: pega en tu respuesta la salida real del comando de tests (no un resumen).

## Antes de cerrar una funcionalidad
- Ejecuta todos los tests: `pytest -q`.
- Ejecuta lint y tipos: `ruff check . && mypy src`.
- Sigue el `quickstart.md` de la funcionalidad de principio a fin y describe lo que se ve en cada paso.
- Ejecuta `/speckit.analyze` y confirma que no queda ningún problema CRITICAL.
- Comprueba que el documento único de estado del proyecto coincide con lo que acabas de verificar. Si dice algo que no puedes demostrar, corrígelo.
- Confirma que no hay secretos en el diff (`git diff --staged` y gitleaks).

## Cómo informar al usuario
- Di exactamente qué se verificó y con qué comando.
- Separa: **verificado** (con evidencia), **no verificado** (y por qué) y **conocido como roto**.
- Nunca digas "completo", "listo" o "funciona" sin la evidencia anterior. Si algo no se pudo comprobar, dilo claramente.
