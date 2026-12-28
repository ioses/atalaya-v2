"""Embeddings multilingües locales (T052, research.md §7).

Modelo `intfloat/multilingual-e5-small` (384 dimensiones), incluido en la imagen y sin red en
ejecución. Todas las comparaciones de Atalaya son simétricas, así que se usa el prefijo
`query: ` en ambos lados, como recomienda E5. Vectores normalizados: similitud = producto escalar.
"""

from __future__ import annotations

from collections.abc import Sequence
from functools import cache
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from atalaya.db.models import Document

MODEL_NAME = "intfloat/multilingual-e5-small"
PREFIX = "query: "
EMBEDDING_DIMENSIONS = 384
# El modelo admite 512 tokens; basta con el título y el comienzo del documento.
MAX_CONTENT_CHARS = 2000
BATCH_SIZE = 16


def document_text(title: str, content: str) -> str:
    return f"{title}\n{content[:MAX_CONTENT_CHARS]}"


class Embedder:
    def __init__(self) -> None:
        self._model: Any = None

    def _load(self) -> Any:
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(MODEL_NAME)
        return self._model

    def prepare(self, texts: Sequence[str]) -> list[str]:
        return [PREFIX + text for text in texts]

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        vectors = self._load().encode(
            self.prepare(texts),
            batch_size=BATCH_SIZE,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return [[float(x) for x in vector] for vector in vectors]


@cache
def get_embedder() -> Embedder:
    return Embedder()


def embed_missing_documents(session: Session) -> int:
    """Calcula el embedding de los documentos que aún no lo tienen; devuelve cuántos."""
    documents = session.scalars(select(Document).where(Document.embedding.is_(None))).all()
    for start in range(0, len(documents), BATCH_SIZE):
        batch = documents[start : start + BATCH_SIZE]
        vectors = get_embedder().embed([document_text(d.title, d.content) for d in batch])
        for document, vector in zip(batch, vectors, strict=True):
            document.embedding = vector
    session.flush()
    return len(documents)
