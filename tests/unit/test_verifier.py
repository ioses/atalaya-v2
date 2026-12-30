"""Verificador de trazabilidad: un caso por regla de research.md §11 (T075; FR-028–FR-031a,
SC-001–SC-004, SC-015).

El verificador es una función pura: recibe las afirmaciones con sus citas y los documentos
cargados de la base, y devuelve los fallos. Aquí se construyen esos datos a mano.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from atalaya.reports.verifier import (
    CitationFacts,
    ClaimFacts,
    DocumentFacts,
    Failure,
    Rules,
    normalize_quote,
    parse_segment_id,
    verify,
)

TOPIC = 7
CUTOFF = datetime(2026, 12, 1, tzinfo=UTC)
S1 = "La Comisión aprobó el reglamento sobre inteligencia artificial."
S2 = " El texto entra en vigor en agosto."
S3 = " «Es un paso histórico», dijo la portavoz."
CONTENT = S1 + S2 + S3


def _segments(*parts: str) -> dict[int, tuple[int, int]]:
    out, start = {}, 0
    for idx, part in enumerate(parts, start=1):
        out[idx] = (start, start + len(part))
        start += len(part)
    return out


DOC = DocumentFacts(
    id=10,
    content=CONTENT,
    retrieved_at=CUTOFF - timedelta(days=3),
    topic_ids=frozenset({TOPIC}),
    segments=_segments(S1, S2, S3),
)
OTHER = DocumentFacts(
    id=11,
    content="Otro documento con una frase suficientemente larga.",
    retrieved_at=CUTOFF - timedelta(days=1),
    topic_ids=frozenset({TOPIC}),
    segments={1: (0, 51)},
)
DOCS = {DOC.id: DOC, OTHER.id: OTHER}


def _quote(doc: DocumentFacts, first: int, last: int) -> str:
    return doc.content[doc.segments[first][0] : doc.segments[last][1]]


def _cite(ids: Sequence[str], quote: str | None = None) -> CitationFacts:
    if quote is None:
        first = parse_segment_id(ids[0])
        last = parse_segment_id(ids[-1])
        assert first and last
        quote = _quote(DOCS[first[0]], first[1], last[1])
    return CitationFacts(segment_ids=tuple(ids), quote=quote)


def _fact(*citations: CitationFacts, claim_id: int = 1, kind: str = "fact") -> ClaimFacts:
    return ClaimFacts(id=claim_id, kind=kind, confidence=None, citations=tuple(citations))


def _run(
    *claims: ClaimFacts, docs: dict[int, DocumentFacts] | None = None, rules: Rules | None = None
) -> list[Failure]:
    return verify(
        topic_id=TOPIC,
        cutoff_at=CUTOFF,
        claims=claims,
        documents=DOCS if docs is None else docs,
        rules=rules or Rules(),
    )


def _rules(failures: list[Failure]) -> set[str]:
    return {f.rule for f in failures}


# --- Casos que pasan ---------------------------------------------------------------------


def test_hecho_tendencia_y_juicio_correctos_pasan() -> None:
    assert (
        _run(
            _fact(_cite(["D10.S1"])),
            _fact(_cite(["D10.S2", "D10.S3"]), claim_id=2, kind="trend"),
            ClaimFacts(id=3, kind="judgment", confidence="medium", citations=()),
        )
        == []
    )


# --- Regla 1: hechos y tendencias citan; los juicios llevan confianza --------------------


@pytest.mark.parametrize("kind", ["fact", "trend"])
def test_hecho_o_tendencia_sin_cita_falla(kind: str) -> None:
    failures = _run(_fact(kind=kind))
    assert failures == [Failure(claim_id=1, rule="missing_citation", detail="")]


def test_juicio_sin_confianza_falla() -> None:
    failures = _run(ClaimFacts(id=4, kind="judgment", confidence=None, citations=()))
    assert failures == [Failure(claim_id=4, rule="missing_confidence", detail="")]


# --- Regla 2: el documento existe y es del tema ------------------------------------------


def test_documento_inexistente_falla() -> None:
    failures = _run(_fact(_cite(["D999.S1"], quote=S1)))
    assert _rules(failures) == {"document_not_found"}
    assert failures[0].detail == "D999.S1"


def test_documento_de_otro_tema_falla() -> None:
    foreign = replace(DOC, topic_ids=frozenset({TOPIC + 1}))
    failures = _run(_fact(_cite(["D10.S1"])), docs={10: foreign})
    assert _rules(failures) == {"other_topic"}


# --- Regla 3: frases existentes, contiguas y del mismo documento -------------------------


def test_identificador_de_frase_inexistente_falla() -> None:
    failures = _run(_fact(_cite(["D10.S9"], quote=S1)))
    assert _rules(failures) == {"segment_not_found"}
    assert failures[0].detail == "D10.S9"


def test_frases_no_contiguas_fallan() -> None:
    failures = _run(_fact(_cite(["D10.S1", "D10.S3"], quote=S1 + S3)))
    assert "not_contiguous" in _rules(failures)


def test_frases_de_dos_documentos_fallan() -> None:
    failures = _run(_fact(_cite(["D10.S3", "D11.S1"], quote=S3)))
    assert "not_contiguous" in _rules(failures)


def test_mas_frases_de_las_permitidas_fallan() -> None:
    failures = _run(_fact(_cite(["D10.S1", "D10.S2"])), rules=Rules(max_segments=1))
    assert _rules(failures) == {"too_many_segments"}


# --- Regla 4: fecha de corte --------------------------------------------------------------


def test_documento_recogido_despues_de_la_fecha_de_corte_falla() -> None:
    late = replace(DOC, retrieved_at=CUTOFF + timedelta(seconds=1))
    failures = _run(_fact(_cite(["D10.S1"])), docs={10: late})
    assert _rules(failures) == {"after_cutoff"}


def test_documento_recogido_justo_en_la_fecha_de_corte_pasa() -> None:
    exact = replace(DOC, retrieved_at=CUTOFF)
    assert _run(_fact(_cite(["D10.S1"])), docs={10: exact}) == []


# --- Regla 5: evidencia pendiente de revisión --------------------------------------------


def test_evidencia_no_revisada_falla() -> None:
    pending = replace(DOC, pending_review=True)
    failures = _run(_fact(_cite(["D10.S1"])), docs={10: pending})
    assert _rules(failures) == {"unreviewed"}


# --- Regla 6: la cita coincide con el texto de las frases --------------------------------


def test_cita_con_diferencias_de_espacios_mayusculas_o_comillas_pasa() -> None:
    variant = '  "ES UN PASO   HISTÓRICO", dijo la portavoz.'
    assert _run(_fact(_cite(["D10.S3"], quote=variant))) == []


@pytest.mark.parametrize(
    "altered",
    [
        " «Es un paso histórico», dijo el portavoz.",  # una letra
        " «Es un paso histórico» dijo la portavoz.",  # una coma
        " «Es un gran paso histórico», dijo la portavoz.",  # una palabra
        " «Es un paso historico», dijo la portavoz.",  # una tilde
    ],
)
def test_cita_con_cualquier_otra_diferencia_falla(altered: str) -> None:
    failures = _run(_fact(_cite(["D10.S3"], quote=altered)))
    assert _rules(failures) == {"quote_mismatch"}


def test_normalizacion_solo_toca_espacios_mayusculas_y_comillas() -> None:
    assert normalize_quote("  «Hola»\n  “Mundo”  ‘x’ ") == '"hola" "mundo" \'x\''
    assert normalize_quote("acción") != normalize_quote("accion")


# --- Regla 7: anti-relleno ---------------------------------------------------------------


def test_cita_mas_corta_que_el_minimo_falla() -> None:
    short = DocumentFacts(
        id=12,
        content="Sí. Una frase bastante más larga que el mínimo.",
        retrieved_at=CUTOFF - timedelta(days=1),
        topic_ids=frozenset({TOPIC}),
        segments={1: (0, 3), 2: (3, 47)},
    )
    failures = _run(_fact(CitationFacts(segment_ids=("D12.S1",), quote="Sí.")), docs={12: short})
    assert _rules(failures) == {"quote_too_short"}


def test_cita_vacia_o_solo_signos_falla() -> None:
    for quote in ("", "   ", "… — ¡! «»"):
        failures = _run(_fact(_cite(["D10.S1"], quote=quote)))
        assert "quote_too_short" in _rules(failures), quote


@pytest.mark.parametrize("bad", ["", "N/A", "_context", "doc1", "D10", "S1", "D10.S0", "d10.s1"])
def test_identificadores_de_relleno_o_mal_formados_fallan(bad: str) -> None:
    failures = _run(_fact(CitationFacts(segment_ids=(bad,), quote=S1)))
    assert _rules(failures) == {"malformed_id"}


def test_cita_sin_identificadores_falla() -> None:
    failures = _run(_fact(CitationFacts(segment_ids=(), quote=S1)))
    assert _rules(failures) == {"malformed_id"}


# --- Una sola afirmación fallida basta para bloquear -------------------------------------


def test_una_sola_afirmacion_fallida_aparece_entre_muchas_correctas() -> None:
    good = [_fact(_cite(["D10.S1"]), claim_id=i) for i in range(1, 30)]
    bad = _fact(_cite(["D999.S1"], quote=S1), claim_id=30)
    failures = _run(*good, bad)
    assert [f.claim_id for f in failures] == [30]


def test_parse_segment_id() -> None:
    assert parse_segment_id("D123.S7") == (123, 7)
    assert parse_segment_id(" D123.S7") is None
    assert parse_segment_id("D0.S1") is None
