"""T037: segmentación en frases con identificador estable (research.md §17)."""

import re

import pytest

from atalaya.ingest.segmentation import segment


def _texts(text: str, language: str) -> list[str]:
    return [text[s.start : s.end] for s in segment(text, language)]


def _non_space(text: str) -> str:
    return re.sub(r"\s+", "", text)


def test_frases_en_espanol_sin_cortar_abreviaturas() -> None:
    text = (
        "El Gobierno de EE. UU. anunció nuevas sanciones. El Sr. Pérez lo confirmó ayer. "
        "¿Habrá respuesta? Según el art. 3, sí."
    )
    assert _texts(text, "es") == [
        "El Gobierno de EE. UU. anunció nuevas sanciones.",
        "El Sr. Pérez lo confirmó ayer.",
        "¿Habrá respuesta?",
        "Según el art. 3, sí.",
    ]


def test_frases_en_ingles_sin_cortar_abreviaturas() -> None:
    text = "The U.S. Treasury acted on Monday. Mr. Smith, e.g. the director, agreed! Next step."
    assert _texts(text, "en") == [
        "The U.S. Treasury acted on Monday.",
        "Mr. Smith, e.g. the director, agreed!",
        "Next step.",
    ]


def test_frases_en_frances_y_comillas() -> None:
    text = "« Nous restons vigilants. » La Commission a publié son rapport. Fin"
    assert _texts(text, "fr") == [
        "« Nous restons vigilants. »",
        "La Commission a publié son rapport.",
        "Fin",
    ]


def test_cada_parrafo_corta_frase_aunque_no_haya_punto() -> None:
    text = "Título sin punto\n\nPrimer párrafo. Segunda frase.\nOtra línea"
    assert _texts(text, "es") == [
        "Título sin punto",
        "Primer párrafo.",
        "Segunda frase.",
        "Otra línea",
    ]


@pytest.mark.parametrize("language", ["es", "en", "fr"])
def test_las_posiciones_cubren_el_texto_sin_solapes_y_en_orden(language: str) -> None:
    text = (
        "  Primera frase.   Segunda frase con U.S. y EE. UU. dentro.\n\n"
        "Tercera… cuarta? «Quinta.» Sexta\n"
    )
    spans = segment(text, language)

    assert [s.index for s in spans] == list(range(1, len(spans) + 1))
    assert all(a.end <= b.start for a, b in zip(spans, spans[1:], strict=False))
    assert all(text[s.start : s.end] == text[s.start : s.end].strip() for s in spans)
    assert _non_space("".join(text[s.start : s.end] for s in spans)) == _non_space(text)


def test_texto_vacio_no_tiene_frases() -> None:
    assert segment("   \n\n ", "es") == []


def test_la_segmentacion_es_estable() -> None:
    text = "Una. Dos. Tres."
    assert segment(text, "es") == segment(text, "es")


def test_documentos_largos_se_segmentan_en_tiempo_lineal() -> None:
    """Caso real: textos completos del Federal Register de ~170 000 caracteres."""
    import time

    text = "The Department of the Treasury amends the regulations. " * 4000  # ~220 000 caracteres
    start = time.perf_counter()
    spans = segment(text, "en")
    assert len(spans) == 4000
    assert time.perf_counter() - start < 1.0
