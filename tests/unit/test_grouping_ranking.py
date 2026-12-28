"""Agrupación por mismo hecho y ranking de candidatas (T057, research.md §8 y §9)."""

from __future__ import annotations

import math

import pytest

from atalaya.signals.grouping import components, signal_to_join
from atalaya.signals.ranking import Candidate, novelty, relevance, select


def test_componentes_conexos_de_pares_del_mismo_hecho() -> None:
    groups = components([1, 2, 3, 4, 5], [(1, 2), (2, 3)])
    assert sorted(sorted(g) for g in groups) == [[1, 2, 3], [4], [5]]


def test_documento_nuevo_se_une_a_la_senal_mas_parecida_con_resultado_si() -> None:
    # signal_id -> (similitud con su documento más parecido, mismo hecho según la evaluación)
    assert signal_to_join({10: (0.95, True), 11: (0.97, False), 12: (0.93, True)}) == 10
    assert signal_to_join({11: (0.97, False)}) is None
    assert signal_to_join({}) is None


def test_relevancia_es_la_proporcion_de_palabras_clave_acotada() -> None:
    assert relevance({"ia", "ley de ia"}, total_keywords=4) == pytest.approx(0.5)
    assert relevance(set(), total_keywords=4) == 0.0
    assert relevance({"a"}, total_keywords=0) == 0.0


def _unit(angle: float) -> list[float]:
    return [math.cos(angle), math.sin(angle)]


def test_novedad_es_uno_menos_la_similitud_maxima_con_senales_existentes() -> None:
    assert novelty(_unit(0.0), []) == 1.0
    assert novelty(_unit(0.0), [_unit(0.0), _unit(1.0)]) == pytest.approx(0.0, abs=1e-9)
    assert novelty(_unit(0.0), [_unit(math.pi / 2)]) == pytest.approx(1.0)


def _cand(key: int, score: float, origins: int) -> Candidate:
    return Candidate(key=key, doc_ids=(key,), relevance=score, novelty=1.0, origins=origins)


def test_ocho_por_ranking_y_dos_huecos_para_pocas_menciones() -> None:
    """Escenario 5: más de 10 candidatas, varias con pocas menciones."""
    strong = [_cand(i, 0.9 - i * 0.01, origins=5) for i in range(12)]
    weak = [_cand(100 + i, 0.1 - i * 0.01, origins=1) for i in range(3)]

    chosen = select(strong + weak)

    assert len(chosen) == 10
    assert [c.key for c, w in chosen if not w] == list(range(8))
    assert [c.key for c, w in chosen if w] == [100, 101]


def test_sin_pocas_menciones_los_huecos_se_rellenan_con_las_siguientes() -> None:
    """Escenario 6."""
    strong = [_cand(i, 0.9 - i * 0.01, origins=5) for i in range(12)]
    chosen = select(strong)
    assert [c.key for c, _ in chosen] == list(range(10))
    assert not any(w for _, w in chosen)


def test_candidata_debil_que_ya_esta_entre_las_ocho_no_ocupa_hueco() -> None:
    cands = [_cand(0, 0.95, origins=1)] + [
        _cand(i, 0.9 - i * 0.01, origins=5) for i in range(1, 12)
    ]
    chosen = select(cands)
    # La 0 entra por ranking; «posible señal débil» marca solo los huecos reservados
    # (data-model.md: signals.weak_candidate), que aquí se rellenan con las siguientes.
    assert [c.key for c, _ in chosen] == list(range(10))
    assert not any(w for _, w in chosen)


def test_menos_candidatas_que_el_limite() -> None:
    assert len(select([_cand(1, 0.5, 1), _cand(2, 0.4, 3)])) == 2
