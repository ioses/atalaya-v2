"""T051: embeddings multilingües locales (research.md §7). Usa el modelo real de la imagen."""

import math

import pytest

from atalaya.signals.embeddings import EMBEDDING_DIMENSIONS, PREFIX, document_text, get_embedder

pytestmark = pytest.mark.slow


def _cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def test_prefijo_query_en_ambos_lados() -> None:
    assert PREFIX == "query: "
    assert get_embedder().prepare(["Hola"]) == ["query: Hola"]


def test_vectores_normalizados_de_384_dimensiones() -> None:
    [vector] = get_embedder().embed(["La Comisión presentó el Programa Marco."])
    assert len(vector) == EMBEDDING_DIMENSIONS == 384
    assert math.isclose(math.sqrt(sum(x * x for x in vector)), 1.0, rel_tol=1e-4)


def test_un_par_traducido_se_parece_mas_que_un_par_sin_relacion() -> None:
    es, en, other = get_embedder().embed(
        [
            "Estados Unidos endurece las sanciones contra Cuba.",
            "The United States tightens sanctions on Cuba.",
            "La receta lleva harina, huevos y azúcar.",
        ]
    )
    assert _cosine(es, en) > _cosine(es, other) + 0.1


def test_texto_del_documento_es_titulo_y_comienzo() -> None:
    text = document_text("Título", "x" * 10_000)
    assert text.startswith("Título\n")
    assert len(text) < 2_100
