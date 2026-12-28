"""T053: calibración de umbrales (research.md §18, contracts/cli.md).

Documentos y etiquetas escritos para el test; los embeddings se fijan a mano para controlar
la similitud de cada par.
"""

from __future__ import annotations

import csv
import hashlib
import math
import tomllib
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from atalaya.db.models import (
    Channel,
    CollectionKind,
    CollectionRun,
    Document,
    DocumentSegment,
    DocumentTopic,
    LicenseStatus,
    PublishedStatus,
    Reliability,
    Source,
    Topic,
)
from atalaya.signals.calibration import (
    CSV_COLUMNS,
    CalibrationError,
    fit,
    read_labels,
    sample_pairs,
    write_pairs_csv,
    write_thresholds,
)

NOW = datetime(2026, 12, 28, tzinfo=UTC)


def _unit(angle: float) -> list[float]:
    """Vector unitario de 384 dimensiones: la similitud coseno entre dos es cos(Δángulo)."""
    vector = [0.0] * 384
    vector[0], vector[1] = math.cos(angle), math.sin(angle)
    return vector


def _topic_with_documents(session: Session, name: str, count: int) -> Topic:
    topic = Topic(name=name, description="d", horizon_year=2030)
    sources = [
        Source(
            name=f"{name} fuente {i}",
            homepage_url="https://s.example/",
            channel=Channel.RSS,
            channel_url=f"https://s{i}.example/rss",
            language="es",
            license_status=LicenseStatus.UNKNOWN,
            reliability=Reliability.C,
        )
        for i in range(3)
    ]
    topic.sources = sources
    session.add(topic)
    session.flush()
    run = CollectionRun(topic_id=topic.id, kind=CollectionKind.MANUAL, started_at=NOW)
    session.add(run)
    session.flush()
    for i in range(count):
        content = f"Primera frase del documento {i}. Segunda frase del documento {i}."
        doc = Document(
            source_id=sources[i % 3].id,
            url=f"https://s.example/{name}/{i}",
            title=f"Documento {i}",
            content=content,
            content_hash=hashlib.sha256(f"{name}/{i}".encode()).hexdigest(),
            language="es",
            published_status=PublishedStatus.KNOWN,
            published_at=NOW - timedelta(days=i),
            license_status=LicenseStatus.UNKNOWN,
            retrieved_at=NOW,
            run_id=run.id,
            embedding=_unit(i * 0.05),
        )
        doc.segments = [
            DocumentSegment(idx=1, start_char=0, end_char=content.index(".") + 1),
            DocumentSegment(idx=2, start_char=content.index(".") + 2, end_char=len(content)),
        ]
        session.add(doc)
        session.flush()
        session.add(DocumentTopic(document_id=doc.id, topic_id=topic.id, matched_keywords=["x"]))
    session.flush()
    return topic


def test_sample_reparte_pares_por_tramos_e_incluye_fuentes_distintas(
    db_session: Session, tmp_path: Path
) -> None:
    topic = _topic_with_documents(db_session, "Tema A", 25)

    pairs = sample_pairs(db_session, topic, per_topic=30, seed=7)

    assert len(pairs) == 30
    similarities = sorted(p.similarity for p in pairs)
    assert similarities[0] < 0.5 < similarities[-1]
    assert sum(p.doc_a.source_id != p.doc_b.source_id for p in pairs) >= 15
    assert len({(p.doc_a.id, p.doc_b.id) for p in pairs}) == 30
    assert sample_pairs(db_session, topic, per_topic=30, seed=7) == pairs

    path = tmp_path / "pares.csv"
    write_pairs_csv(pairs, path)
    raw = path.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    rows = list(csv.DictReader(path.read_text(encoding="utf-8-sig").splitlines(), delimiter=";"))
    assert list(rows[0]) == CSV_COLUMNS
    assert rows[0]["tema"] == "Tema A"
    assert rows[0]["mismo_hecho"] == "" and rows[0]["origen"] == ""
    assert rows[0]["doc_a_inicio"].startswith("Primera frase del documento")


def test_sample_falla_si_un_tema_tiene_menos_de_20_documentos(db_session: Session) -> None:
    topic = _topic_with_documents(db_session, "Tema pequeño", 12)
    with pytest.raises(CalibrationError, match="menos de 20 documentos"):
        sample_pairs(db_session, topic, per_topic=30, seed=1)


def _labelled_csv(path: Path, rows: list[tuple[float, str, str, int]]) -> None:
    """Filas: (similitud, mismo_hecho, origen, días entre las dos fechas)."""
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS, delimiter=";")
        writer.writeheader()
        for i, (sim, same, origin, days) in enumerate(rows, start=1):
            writer.writerow(
                {
                    **dict.fromkeys(CSV_COLUMNS, ""),
                    "par_id": str(i),
                    "tema": "T",
                    "doc_a_id": str(i),
                    "doc_b_id": str(100 + i),
                    "doc_a_url": "https://a",
                    "doc_b_url": "https://b",
                    "doc_a_titulo": "Texto de la fuente",
                    "doc_a_inicio": "Texto de la fuente",
                    "doc_a_fecha": "2026-12-01",
                    "doc_b_fecha": (datetime(2026, 12, 1) + timedelta(days=days))
                    .date()
                    .isoformat(),
                    "similitud": f"{sim:.4f}",
                    "mismo_hecho": same,
                    "origen": origin,
                }
            )


ROWS = [
    (0.98, "sí", "mismo", 0),
    (0.96, "sí", "mismo", 1),
    (0.93, "sí", "no_se_sabe", 2),
    (0.90, "sí", "independiente", 3),
    (0.86, "sí", "independiente", 5),
    (0.84, "no", "independiente", 0),
    (0.80, "sí", "independiente", 9),
    (0.70, "no", "independiente", 0),
    (0.60, "no", "independiente", 0),
    (0.40, "no", "independiente", 0),
]


def test_fit_calcula_los_cuatro_umbrales_con_el_metodo_documentado(tmp_path: Path) -> None:
    path = tmp_path / "pares.csv"
    _labelled_csv(path, ROWS)

    result = fit(read_labels([path]))

    # Mismo hecho: el umbral que maximiza F1 es 0.80 (6 aciertos, 1 falso positivo).
    assert result.same_fact == pytest.approx(0.80)
    # Percentil 95 de los días entre pares del mismo hecho (0,1,2,3,5,9), redondeado hacia arriba.
    assert result.same_fact_window_days == 9
    # Mismo origen: el umbral más bajo con precisión ≥ 0,95 para "mismo".
    assert result.same_origin == pytest.approx(0.96)
    # Indeterminado: ningún par "mismo" o "no_se_sabe" puede quedar por debajo.
    assert result.undetermined_low == pytest.approx(0.93)
    assert result.pairs == 10


def test_fit_rechaza_etiquetas_no_validas_indicando_la_fila(tmp_path: Path) -> None:
    path = tmp_path / "pares.csv"
    _labelled_csv(path, [(0.9, "quizá", "mismo", 0), (0.5, "no", "independiente", 0)])
    with pytest.raises(CalibrationError, match="fila 2"):
        read_labels([path])

    _labelled_csv(path, [(0.9, "sí", "", 0)])
    with pytest.raises(CalibrationError, match="fila 2"):
        read_labels([path])


def test_fit_acepta_comas_y_varios_archivos(tmp_path: Path) -> None:
    first, second = tmp_path / "a.csv", tmp_path / "b.csv"
    _labelled_csv(first, ROWS[:5])
    _labelled_csv(second, ROWS[5:])
    text = second.read_text(encoding="utf-8-sig").replace(";", ",")
    second.write_text(text, encoding="utf-8-sig")

    assert fit(read_labels([first, second])).pairs == 10


def test_write_thresholds_y_copia_sin_texto(tmp_path: Path) -> None:
    labels = tmp_path / "pares-tema-2026-12-28.csv"
    _labelled_csv(labels, ROWS)
    config_dir, out_dir = tmp_path / "config", tmp_path / "calibration"
    config_dir.mkdir()
    out_dir.mkdir()
    result = fit(read_labels([labels]))

    thresholds_path, report_path, copies = write_thresholds(
        result, [labels], config_dir=config_dir, calibration_dir=out_dir, today=NOW.date()
    )

    data = tomllib.loads(thresholds_path.read_text(encoding="utf-8"))
    assert set(data) >= {"same_fact", "same_fact_window_days", "same_origin", "undetermined_low"}
    assert data["pairs"] == 10 and data["date"] == "2026-12-28"
    assert "Matriz de confusión" in report_path.read_text(encoding="utf-8")
    [copy] = copies
    assert copy.name == "pares-tema-2026-12-28-sin-texto.csv"
    copy_text = copy.read_text(encoding="utf-8-sig")
    assert "doc_a_titulo" not in copy_text and "doc_a_inicio" not in copy_text
    assert "Texto de la fuente" not in copy_text
