"""Reglas de mismo origen y recuento de orígenes (T056, research.md §8)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from atalaya.config import Thresholds
from atalaya.db.models import PairDecidedBy, PairOrigin
from atalaya.signals.origins import (
    DocView,
    OriginLink,
    apply_rules,
    boilerplate_sentences,
    count_origins,
    effective_origin,
    is_candidate,
)

NOW = datetime(2026, 12, 28, tzinfo=UTC)
MARKERS = ["EFE", "Europa Press", "Reuters", "AP"]
THRESHOLDS = Thresholds(same_fact=0.9, same_fact_window_days=4)


def _doc(
    doc_id: int,
    source_id: int,
    sentences: list[str],
    url: str | None = None,
    days_ago: int = 0,
) -> DocView:
    return DocView(
        id=doc_id,
        source_id=source_id,
        url=url or f"https://s{source_id}.example/{doc_id}",
        sentences=tuple(sentences),
        date=NOW - timedelta(days=days_ago),
    )


def test_misma_url_canonica_es_mismo_hecho_y_mismo_origen_sin_modelo() -> None:
    a = _doc(1, 1, ["Uno."], url="https://www.federalregister.gov/documents/2026/x?utm_source=rss")
    b = _doc(2, 2, ["Dos."], url="http://federalregister.gov/documents/2026/x/")

    result = apply_rules(a, b, MARKERS)

    assert result is not None
    assert result.decided_by == PairDecidedBy.RULE_CANONICAL
    assert result.same_fact is True and result.origin == PairOrigin.SAME


def test_copia_casi_literal_por_frases_identicas() -> None:
    shared = [
        "El Gobierno aprueba la ley de IA.",
        "Entrará en vigor en marzo.",
        "La oposición votó en contra.",
    ]
    a = _doc(1, 1, [*shared, "Fin del artículo A."])
    b = _doc(
        2,
        2,
        [
            "EL GOBIERNO aprueba la ley de IA",
            "Entrará en vigor en marzo",
            "La oposición votó en contra",
            "Otra.",
            "Más.",
        ],
    )

    result = apply_rules(a, b, MARKERS)

    assert result is not None
    assert result.decided_by == PairDecidedBy.RULE_NEAR_DUPLICATE
    assert result.same_fact is True and result.origin == PairOrigin.SAME


def test_copia_casi_literal_exige_al_menos_tres_frases_comunes() -> None:
    # La mitad de las frases del más corto (2 de 2), pero solo 2 frases comunes.
    a = _doc(1, 1, ["El Gobierno aprueba la ley de IA.", "Entrará en vigor en marzo."])
    b = _doc(2, 2, ["El Gobierno aprueba la ley de IA.", "Entrará en vigor en marzo.", "Otra."])
    assert apply_rules(a, b, MARKERS) is None


def test_frases_de_plantilla_de_la_fuente_no_cuentan_para_la_copia() -> None:
    """Una frase en más del 20 % de los documentos de su fuente (y en al menos 2) es plantilla."""
    template = ["Vídeos relacionados:", "Leer más.", "Suscríbete al boletín."]
    source_1 = [
        _doc(i, 1, [f"Noticia propia {i}.", f"Otro dato {i}.", *template]) for i in range(1, 6)
    ]
    source_2 = [_doc(i, 2, [f"Crónica {i}.", f"Más datos {i}.", *template]) for i in range(10, 13)]
    boilerplate = boilerplate_sentences([*source_1, *source_2])
    assert {"leer más", "vídeos relacionados"} <= boilerplate[1]
    assert "noticia propia 1" not in boilerplate[1]

    a, b = source_1[0], source_2[0]
    # Sin quitar la plantilla serían 3 frases comunes de 5: copia casi literal.
    assert apply_rules(a, b, MARKERS) is not None
    assert apply_rules(a, b, MARKERS, boilerplate) is None


def test_en_una_fuente_con_pocos_documentos_una_frase_sola_no_es_plantilla() -> None:
    docs = [_doc(1, 1, ["Única frase del uno.", "Común."]), _doc(2, 1, ["Otra del dos.", "Común."])]
    boilerplate = boilerplate_sentences(docs)
    assert boilerplate[1] == {"común"}


def test_menos_de_la_mitad_de_frases_identicas_no_es_copia() -> None:
    a = _doc(1, 1, ["Frase común.", "Propia uno.", "Propia dos."])
    b = _doc(2, 2, ["Frase común.", "Otra cosa.", "Algo más."])
    assert apply_rules(a, b, MARKERS) is None


def test_marcador_de_agencia_comun_fija_el_origen_y_el_modelo_decide_el_hecho() -> None:
    a = _doc(1, 1, ["Madrid, 3 dic (EFE).- El ministerio anuncia un plan.", "Detalles."])
    b = _doc(2, 2, ["El ministerio presentó otro plan.", "Texto. EFE"])

    result = apply_rules(a, b, MARKERS)

    assert result is not None
    assert result.decided_by == PairDecidedBy.RULE_AGENCY
    assert result.same_fact is None  # lo decide el modelo
    assert result.origin == PairOrigin.SAME and result.marker == "EFE"


def test_marcador_solo_como_palabra_completa_y_respetando_mayusculas() -> None:
    a = _doc(1, 1, ["Hay un apagón en la capital.", "Afecta a tres barrios."])
    b = _doc(2, 2, ["Los AP exams se retrasan.", "La junta lo anunció ayer."])
    # «apagón» no es «AP»; en b sí aparece «AP» pero no en a.
    assert apply_rules(a, b, MARKERS) is None


def test_candidato_por_similitud_y_ventana() -> None:
    a, b = _doc(1, 1, ["x"]), _doc(2, 2, ["y"], days_ago=4)
    far = _doc(3, 2, ["z"], days_ago=5)
    assert is_candidate(0.95, a, b, THRESHOLDS)
    assert not is_candidate(0.89, a, b, THRESHOLDS)
    assert not is_candidate(0.99, a, far, THRESHOLDS)


def test_independiente_del_modelo_no_cuenta_en_la_misma_fuente() -> None:
    a, b, c = _doc(1, 1, ["x"]), _doc(2, 1, ["y"]), _doc(3, 2, ["z"])
    assert effective_origin(a, b, PairOrigin.INDEPENDENT) == PairOrigin.SAME
    assert effective_origin(a, c, PairOrigin.INDEPENDENT) == PairOrigin.INDEPENDENT
    assert effective_origin(a, c, PairOrigin.UNKNOWN) == PairOrigin.UNKNOWN


def test_cinco_copias_de_agencia_son_un_origen_y_tres_medios_propios_son_tres() -> None:
    """Escenario 7 de la Historia 2."""
    agency = [_doc(i, i, ["x"]) for i in range(1, 6)]
    links = [OriginLink(1, j, PairOrigin.SAME) for j in range(2, 6)]
    assert count_origins(agency, links) == (1, 0)

    own = [_doc(i, i, ["x"]) for i in range(10, 13)]
    links = [
        OriginLink(10, 11, PairOrigin.INDEPENDENT),
        OriginLink(11, 12, PairOrigin.INDEPENDENT),
    ]
    assert count_origins(own, links) == (3, 0)


def test_no_se_sabe_cuenta_como_un_solo_origen_marcado_como_indeterminado() -> None:
    docs = [_doc(1, 1, ["x"]), _doc(2, 2, ["y"]), _doc(3, 3, ["z"])]
    links = [OriginLink(1, 2, PairOrigin.UNKNOWN), OriginLink(2, 3, PairOrigin.INDEPENDENT)]
    # {1, 2} es un solo origen (indeterminado) y 3 es otro.
    assert count_origins(docs, links) == (2, 1)


def test_documentos_de_la_misma_fuente_son_un_solo_origen() -> None:
    docs = [_doc(1, 1, ["x"]), _doc(2, 1, ["y"]), _doc(3, 2, ["z"])]
    links = [OriginLink(1, 2, PairOrigin.INDEPENDENT), OriginLink(1, 3, PairOrigin.INDEPENDENT)]
    assert count_origins(docs, links) == (2, 0)
