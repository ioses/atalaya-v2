#!/bin/sh
# Con argumentos (p. ej. `docker compose run --rm app pytest -q`) ejecuta ese comando.
# Sin argumentos aplica las migraciones y arranca la aplicación.
set -e

if [ "$#" -gt 0 ]; then
    exec "$@"
fi

alembic upgrade head
exec atalaya serve
