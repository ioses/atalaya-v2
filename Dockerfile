# Imagen de la aplicación Atalaya (plan.md, research.md §7 y §13).
FROM python:3.12-slim

# Bibliotecas de sistema que necesita WeasyPrint para generar PDF, y fuentes con tildes.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz0b libharfbuzz-subset0 \
        fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    HF_HOME=/opt/hf

WORKDIR /app

# Dependencias primero, para aprovechar la caché de capas. Incluye el grupo dev porque los
# tests, ruff y mypy se ejecutan dentro del contenedor (quickstart.md, paso 11).
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project

# Modelo de embeddings descargado en el build: en ejecución no se descarga nada.
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('intfloat/multilingual-e5-small')"
ENV HF_HUB_OFFLINE=1

COPY . .
RUN uv sync --frozen

RUN chmod +x /app/docker/entrypoint.sh \
    && useradd --create-home --uid 1000 atalaya \
    && chown -R atalaya:atalaya /app
USER atalaya

EXPOSE 8000
ENTRYPOINT ["/app/docker/entrypoint.sh"]
