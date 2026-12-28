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
from sqlalchemy import select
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
    free_path,
    labelled_pairs,
    neighbor_pairs,
    read_labels,
    render_report,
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


def _docs(session: Session, topic: Topic) -> list[Document]:
    return list(
        session.scalars(
            select(Document)
            .join(DocumentTopic, DocumentTopic.document_id == Document.id)
            .where(DocumentTopic.topic_id == topic.id)
            .order_by(Document.id)
        )
    )


def _without_ties(session: Session, docs: list[Document]) -> None:
    """Separaciones crecientes entre ángulos: cada documento tiene un único vecino más próximo."""
    for i, doc in enumerate(docs):
        doc.embedding = _unit(i * 0.05 + i * i * 0.002)
    session.flush()


def _first_neighbors(docs: list[Document]) -> set[frozenset[int]]:
    """Cálculo independiente de los primeros vecinos permitidos, para comparar."""

    def allowed(a: Document, b: Document) -> bool:
        if a.source_id != b.source_id:
            return True
        assert a.published_at and b.published_at
        return abs((a.published_at - b.published_at).days) <= 5

    def sim(a: Document, b: Document) -> float:
        return float(sum(x * y for x, y in zip(a.embedding, b.embedding, strict=True)))

    keys = set()
    for a in docs:
        best = max((b for b in docs if b.id != a.id and allowed(a, b)), key=lambda b: sim(a, b))
        keys.add(frozenset((a.id, best.id)))
    return keys


def test_vecinos_empareja_cada_documento_con_el_mas_parecido_permitido(
    db_session: Session,
) -> None:
    topic = _topic_with_documents(db_session, "Tema V", 24)
    docs = _docs(db_session, topic)
    # d0 y d3: misma fuente, 3 días de diferencia, idénticos → par permitido.
    docs[3].embedding = _unit(0.0)
    # d1 y d7: misma fuente, 6 días de diferencia, idénticos → par no permitido.
    docs[7].embedding = _unit(0.05)
    db_session.flush()

    pairs = neighbor_pairs(db_session, topic, count=100, exclude=set())
    keys = {frozenset((p.doc_a.id, p.doc_b.id)) for p in pairs}

    assert frozenset((docs[0].id, docs[3].id)) in keys
    assert frozenset((docs[1].id, docs[7].id)) not in keys
    for p in pairs:
        if p.doc_a.source_id == p.doc_b.source_id:
            assert p.doc_a.published_at and p.doc_b.published_at
            assert abs((p.doc_a.published_at - p.doc_b.published_at).days) <= 5
    assert len(keys) == len(pairs)


def test_vecinos_prioriza_la_similitud_y_excluye_los_pares_ya_etiquetados(
    db_session: Session,
) -> None:
    topic = _topic_with_documents(db_session, "Tema W", 24)
    docs = _docs(db_session, topic)
    _without_ties(db_session, docs)

    first = _first_neighbors(_docs(db_session, topic))
    every = neighbor_pairs(db_session, topic, count=len(first), exclude=set())
    assert {frozenset((p.doc_a.id, p.doc_b.id)) for p in every} == first
    top = neighbor_pairs(db_session, topic, count=5, exclude=set(), seed=3)
    best = sorted((p.similarity for p in every), reverse=True)[:5]
    assert sorted((p.similarity for p in top), reverse=True) == pytest.approx(best)
    assert top == neighbor_pairs(db_session, topic, count=5, exclude=set(), seed=3)

    labelled = {frozenset((top[0].doc_a.id, top[0].doc_b.id))}  # un primer vecino real
    again = neighbor_pairs(db_session, topic, count=100, exclude=labelled)
    assert len(again) == 100
    assert labelled.isdisjoint({frozenset((p.doc_a.id, p.doc_b.id)) for p in again})


def test_vecinos_completa_con_segundos_vecinos_si_faltan_pares(db_session: Session) -> None:
    topic = _topic_with_documents(db_session, "Tema X", 24)
    _without_ties(db_session, _docs(db_session, topic))
    first_keys = _first_neighbors(_docs(db_session, topic))
    # Con vecinos en línea, los primeros vecinos dan menos pares distintos que documentos.
    assert len(first_keys) < 24
    more = neighbor_pairs(db_session, topic, count=len(first_keys) + 10, exclude=set())
    assert len(more) == len(first_keys) + 10
    assert first_keys <= {frozenset((p.doc_a.id, p.doc_b.id)) for p in more}
    assert len({frozenset((p.doc_a.id, p.doc_b.id)) for p in more}) == len(more)


def test_labelled_pairs_lee_los_ids_de_los_csv_existentes(tmp_path: Path) -> None:
    _labelled_csv(tmp_path / "pares-t-2026-12-28.csv", ROWS[:2])
    (tmp_path / "pares-t-2026-12-28-sin-texto.csv").write_text("basura", encoding="utf-8")
    # Excel puede guardar en ANSI: no debe impedir leer los ids.
    (tmp_path / "pares-u-2026-12-28.csv").write_bytes(
        "par_id;doc_a_id;doc_b_id;tema\r\n1;7;8;Pol\xedtica\r\n".encode("cp1252")
    )

    assert labelled_pairs(tmp_path) == {
        frozenset((1, 101)),
        frozenset((2, 102)),
        frozenset((7, 8)),
    }


def test_free_path_nunca_sobrescribe_un_csv_existente(tmp_path: Path) -> None:
    path = tmp_path / "pares-t-2026-12-28.csv"
    assert free_path(path) == path
    path.write_text("etiquetado", encoding="utf-8")
    second = free_path(path)
    assert second == tmp_path / "pares-t-2026-12-28-2.csv"
    second.write_text("x", encoding="utf-8")
    assert free_path(path) == tmp_path / "pares-t-2026-12-28-3.csv"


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


def test_fit_calcula_los_dos_umbrales_con_el_metodo_documentado(tmp_path: Path) -> None:
    path = tmp_path / "pares.csv"
    _labelled_csv(path, ROWS)

    result = fit(read_labels([path]))

    # Mismo hecho: el umbral que maximiza F1 es 0.80 (6 aciertos, 1 falso positivo).
    assert result.same_fact == pytest.approx(0.80)
    # Percentil 95 de los días entre pares del mismo hecho (0,1,2,3,5,9), redondeado hacia arriba.
    assert result.same_fact_window_days == 9
    assert result.pairs == 10
    # Con menos de 20 pares del mismo hecho, los valores son provisionales.
    assert result.provisional and result.support["same_fact"] == (6, 4)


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
    assert set(data) == {
        "date",
        "pairs",
        "same_fact",
        "same_fact_window_days",
        "status",
        "positives",
    }
    assert data["pairs"] == 10 and data["date"] == "2026-12-28"
    assert data["status"] == "provisional" and data["positives"] == 6
    assert "provisional, 6 positivos" in thresholds_path.read_text(encoding="utf-8")
    assert "Matriz de confusión" in report_path.read_text(encoding="utf-8")
    [copy] = copies
    assert copy.name == "pares-tema-2026-12-28-sin-texto.csv"
    copy_text = copy.read_text(encoding="utf-8-sig")
    assert "doc_a_titulo" not in copy_text and "doc_a_inicio" not in copy_text
    assert "Texto de la fuente" not in copy_text


def test_con_20_positivos_no_es_provisional(tmp_path: Path) -> None:
    path = tmp_path / "pares.csv"
    rows = [(0.95 - i * 0.001, "sí", "independiente", i % 3) for i in range(20)]
    _labelled_csv(path, rows + [(0.5, "no", "independiente", 0)])
    result = fit(read_labels([path]))
    assert not result.provisional
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    thresholds_path, _, _ = write_thresholds(
        result, [path], config_dir=config_dir, calibration_dir=tmp_path, today=NOW.date()
    )
    data = tomllib.loads(thresholds_path.read_text(encoding="utf-8"))
    assert "status" not in data and data["positives"] == 20


# Caso real (2026-12-28): los pares más parecidos son de hechos distintos y ningún umbral da
# precisión ≥ 0,95 para «mismo».
MIXED_ROWS = [
    (0.95, "no", "independiente", 0),
    (0.94, "no", "independiente", 2),
    (0.93, "sí", "mismo", 1),
    (0.92, "no", "independiente", 3),
    (0.91, "sí", "independiente", 0),
    (0.90, "sí", "mismo", 0),
    (0.89, "no", "independiente", 1),
    (0.80, "no", "independiente", 0),
]


def test_fit_advierte_cuando_la_similitud_falla_en_la_zona_alta(tmp_path: Path) -> None:
    path = tmp_path / "pares.csv"
    _labelled_csv(path, MIXED_ROWS)

    result = fit(read_labels([path]))

    assert any("solo 3 pares" in w.lower() for w in result.warnings)
    assert any("zona alta" in w for w in result.warnings)


def test_informe_muestra_positivos_y_negativos_de_cada_umbral(tmp_path: Path) -> None:
    path = tmp_path / "pares.csv"
    _labelled_csv(path, ROWS)

    report = render_report(fit(read_labels([path])), [path], NOW.date())

    # same_fact: 6 «sí» y 4 «no»; ventana: 6 pares con fecha.
    assert "| same_fact | 0.8000 | 6 | 4 |" in report
    assert "| same_fact_window_days | 9 | 6 | — |" in report
    assert "same_origin" not in report
    assert "provisional" in report
    assert "## Advertencias" in report


def test_cli_fit_dry_run_no_escribe_nada(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from atalaya import cli

    path = tmp_path / "pares.csv"
    _labelled_csv(path, ROWS)
    config_dir, out_dir = tmp_path / "config", tmp_path / "calibration"
    config_dir.mkdir()
    out_dir.mkdir()
    monkeypatch.setenv("CONFIG_DIR", str(config_dir))
    monkeypatch.setenv("CALIBRATION_DIR", str(out_dir))

    assert cli.main(["calibrate", "fit", "--dry-run", str(path)]) == 0

    assert "| same_fact | 0.8000 | 6 | 4 |" in capsys.readouterr().out
    assert list(config_dir.iterdir()) == [] and list(out_dir.iterdir()) == []
