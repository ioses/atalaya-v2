"""Calibración de los umbrales de similitud (T054, research.md §18, contracts/cli.md).

`sample_pairs` elige pares de documentos de un tema repartidos por tramos de similitud; el
analista los etiqueta en un CSV; `fit` calcula los cuatro umbrales con el método de research.md.
"""

from __future__ import annotations

import csv
import math
import random
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from atalaya.db.models import Document, DocumentTopic, Topic

MIN_DOCUMENTS = 20
BINS = 5
START_CHARS = 300
UNKNOWN_DATE = "desconocida"
SAME_FACT_VALUES = {"sí": True, "si": True, "no": False}
ORIGIN_VALUES = ("mismo", "independiente", "no_se_sabe")
SAME_ORIGIN_MIN_PRECISION = 0.95
WINDOW_PERCENTILE = 0.95
TEXT_COLUMNS = ("doc_a_titulo", "doc_a_inicio", "doc_b_titulo", "doc_b_inicio")
CSV_COLUMNS = [
    "par_id", "tema",
    "doc_a_id", "doc_a_url", "doc_a_titulo", "doc_a_inicio", "doc_a_fecha",
    "doc_b_id", "doc_b_url", "doc_b_titulo", "doc_b_inicio", "doc_b_fecha",
    "similitud", "mismo_hecho", "origen",
]  # fmt: skip


class CalibrationError(Exception):
    pass


# --- Muestreo ------------------------------------------------------------------------------


@dataclass(frozen=True)
class Pair:
    topic_name: str
    doc_a: Document
    doc_b: Document
    similarity: float


def _topic_documents(session: Session, topic: Topic) -> list[Document]:
    return list(
        session.scalars(
            select(Document)
            .join(DocumentTopic, DocumentTopic.document_id == Document.id)
            .where(DocumentTopic.topic_id == topic.id, Document.embedding.is_not(None))
            .order_by(Document.id)
        )
    )


def sample_pairs(session: Session, topic: Topic, per_topic: int, seed: int) -> list[Pair]:
    documents = _topic_documents(session, topic)
    if len(documents) < MIN_DOCUMENTS:
        raise CalibrationError(
            f"El tema «{topic.name}» tiene menos de {MIN_DOCUMENTS} documentos "
            f"({len(documents)}): recoge más antes de calibrar."
        )
    vectors = np.array([np.asarray(d.embedding, dtype=float) for d in documents])
    similarities = vectors @ vectors.T
    pairs = [
        Pair(topic.name, documents[i], documents[j], float(similarities[i, j]))
        for i in range(len(documents))
        for j in range(i + 1, len(documents))
    ]
    pairs.sort(key=lambda p: (p.similarity, p.doc_a.id, p.doc_b.id))
    if len(pairs) <= per_topic:
        return pairs

    rng = random.Random(seed)  # noqa: S311 (muestreo reproducible, no criptografía)
    strata = [pairs[k * len(pairs) // BINS : (k + 1) * len(pairs) // BINS] for k in range(BINS)]
    chosen: list[Pair] = []
    for k, stratum in enumerate(strata):
        quota = per_topic // BINS + (1 if k >= BINS - per_topic % BINS else 0)
        cross = [p for p in stratum if p.doc_a.source_id != p.doc_b.source_id]
        take = rng.sample(cross, min(len(cross), math.ceil(quota / 2)))
        rest = [p for p in stratum if p not in take]
        take += rng.sample(rest, min(len(rest), quota - len(take)))
        chosen += take
    rng.shuffle(chosen)  # orden aleatorio: que la posición no sugiera la respuesta
    return chosen


def _start(document: Document) -> str:
    text = " ".join(document.content[s.start_char : s.end_char] for s in document.segments[:2])
    return text[:START_CHARS]


def _date(document: Document) -> str:
    return document.published_at.date().isoformat() if document.published_at else UNKNOWN_DATE


def write_pairs_csv(pairs: Sequence[Pair], path: Path) -> None:
    """CSV con separador «;» y BOM para que Excel en español lo abra en columnas."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS, delimiter=";")
        writer.writeheader()
        for number, pair in enumerate(pairs, start=1):
            a, b = pair.doc_a, pair.doc_b
            writer.writerow(
                {
                    "par_id": number,
                    "tema": pair.topic_name,
                    "doc_a_id": a.id,
                    "doc_a_url": a.url,
                    "doc_a_titulo": a.title,
                    "doc_a_inicio": _start(a),
                    "doc_a_fecha": _date(a),
                    "doc_b_id": b.id,
                    "doc_b_url": b.url,
                    "doc_b_titulo": b.title,
                    "doc_b_inicio": _start(b),
                    "doc_b_fecha": _date(b),
                    # Coma decimal: Excel en español la lee como número sin alterarla.
                    "similitud": f"{pair.similarity:.4f}".replace(".", ","),
                    "mismo_hecho": "",
                    "origen": "",
                }
            )


# --- Ajuste --------------------------------------------------------------------------------


@dataclass(frozen=True)
class Label:
    similarity: float
    same_fact: bool
    origin: str
    days_apart: int | None


def _parse_date(value: str) -> date | None:
    value = value.strip()
    if not value or value == UNKNOWN_DATE:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d/%m/%y"):  # Excel guarda las fechas como dd/mm/aaaa
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    return None


def _parse_similarity(value: str, row: int) -> float:
    try:
        similarity = float(value.strip().replace(",", "."))
    except ValueError:
        raise CalibrationError(f"Fila {row}: similitud no válida ({value!r}).") from None
    if not -1.0 <= similarity <= 1.0:
        raise CalibrationError(f"Fila {row}: la similitud debe estar entre -1 y 1 ({value!r}).")
    return similarity


def read_labels(paths: Iterable[Path]) -> list[Label]:
    labels: list[Label] = []
    for path in paths:
        text = path.read_text(encoding="utf-8-sig")
        header = text.splitlines()[0] if text else ""
        delimiter = ";" if header.count(";") >= header.count(",") else ","
        for row_number, row in enumerate(csv.DictReader(text.splitlines(), delimiter=delimiter), 2):
            same = SAME_FACT_VALUES.get((row.get("mismo_hecho") or "").strip().lower())
            origin = (row.get("origen") or "").strip().lower()
            if same is None:
                raise CalibrationError(
                    f"{path.name}, fila {row_number}: «mismo_hecho» debe ser «sí» o «no»."
                )
            if origin not in ORIGIN_VALUES:
                raise CalibrationError(
                    f"{path.name}, fila {row_number}: «origen» debe ser mismo, independiente "
                    "o no_se_sabe."
                )
            a, b = _parse_date(row["doc_a_fecha"]), _parse_date(row["doc_b_fecha"])
            labels.append(
                Label(
                    similarity=_parse_similarity(row["similitud"], row_number),
                    same_fact=same,
                    origin=origin,
                    days_apart=abs((a - b).days) if a and b else None,
                )
            )
    if not labels:
        raise CalibrationError("No hay pares etiquetados.")
    return labels


@dataclass(frozen=True)
class Confusion:
    tp: int
    fp: int
    fn: int
    tn: int


@dataclass(frozen=True)
class FitResult:
    same_fact: float
    same_fact_window_days: int
    same_origin: float
    undetermined_low: float
    pairs: int
    confusion: dict[str, Confusion] = field(default_factory=dict)


def _confusion(labels: Sequence[Label], threshold: float, positive: list[bool]) -> Confusion:
    predicted = [label.similarity >= threshold for label in labels]
    pairs = list(zip(predicted, positive, strict=True))
    return Confusion(
        tp=sum(p and t for p, t in pairs),
        fp=sum(p and not t for p, t in pairs),
        fn=sum(not p and t for p, t in pairs),
        tn=sum(not p and not t for p, t in pairs),
    )


def _f1(c: Confusion) -> float:
    return 2 * c.tp / (2 * c.tp + c.fp + c.fn) if c.tp else 0.0


def fit(labels: Sequence[Label]) -> FitResult:
    candidates = sorted({label.similarity for label in labels})
    same_fact_truth = [label.same_fact for label in labels]
    if not any(same_fact_truth) or all(same_fact_truth):
        raise CalibrationError(
            "Hacen falta pares etiquetados como «sí» y como «no» en mismo_hecho."
        )
    # Mismo hecho: el umbral que maximiza F1 (en empate, el más alto, más preciso).
    same_fact = max(candidates, key=lambda t: (_f1(_confusion(labels, t, same_fact_truth)), t))

    days = sorted(
        label.days_apart for label in labels if label.same_fact and label.days_apart is not None
    )
    if not days:
        raise CalibrationError(
            "Ningún par del mismo hecho tiene las dos fechas: no se puede fijar la ventana."
        )
    window = days[math.ceil(WINDOW_PERCENTILE * len(days)) - 1]  # percentil por rango cercano

    origin_truth = [label.origin == "mismo" for label in labels]
    viable = [
        t
        for t in candidates
        if (c := _confusion(labels, t, origin_truth)).tp
        and c.tp / (c.tp + c.fp) >= SAME_ORIGIN_MIN_PRECISION
    ]
    if not viable:
        raise CalibrationError(
            "No hay pares «mismo» suficientes para fijar el umbral de mismo origen."
        )
    same_origin = min(viable)

    not_independent = [lab.similarity for lab in labels if lab.origin in ("mismo", "no_se_sabe")]
    # Ningún par «mismo» o «no_se_sabe» puede quedar por debajo (evita la falsa corroboración).
    undetermined_low = min(min(not_independent), same_origin)

    return FitResult(
        same_fact=same_fact,
        same_fact_window_days=window,
        same_origin=same_origin,
        undetermined_low=undetermined_low,
        pairs=len(labels),
        confusion={
            "same_fact": _confusion(labels, same_fact, same_fact_truth),
            "same_origin": _confusion(labels, same_origin, origin_truth),
        },
    )


def write_thresholds(
    result: FitResult,
    sources: Sequence[Path],
    *,
    config_dir: Path,
    calibration_dir: Path,
    today: date,
) -> tuple[Path, Path, list[Path]]:
    """Escribe config/thresholds.toml, el informe y las copias de los CSV sin columnas de texto."""
    thresholds = config_dir / "thresholds.toml"
    thresholds.write_text(
        "# Umbrales calibrados con pares etiquetados por el analista (research.md §18).\n"
        f'date = "{today.isoformat()}"\n'
        f"pairs = {result.pairs}\n"
        f"same_fact = {result.same_fact:.4f}\n"
        f"same_fact_window_days = {result.same_fact_window_days}\n"
        f"same_origin = {result.same_origin:.4f}\n"
        f"undetermined_low = {result.undetermined_low:.4f}\n",
        encoding="utf-8",
    )

    lines = [
        f"# Informe de calibración ({today.isoformat()})",
        "",
        f"Pares etiquetados: {result.pairs}. Archivos: {', '.join(p.name for p in sources)}.",
        "",
        "| Umbral | Valor |",
        "|---|---|",
        f"| same_fact | {result.same_fact:.4f} |",
        f"| same_fact_window_days | {result.same_fact_window_days} |",
        f"| same_origin | {result.same_origin:.4f} |",
        f"| undetermined_low | {result.undetermined_low:.4f} |",
    ]
    for name, c in result.confusion.items():
        lines += [
            "",
            f"## Matriz de confusión: {name}",
            "",
            "| | Etiqueta sí | Etiqueta no |",
            "|---|---|---|",
            f"| Predicho sí | {c.tp} | {c.fp} |",
            f"| Predicho no | {c.fn} | {c.tn} |",
        ]
    report = calibration_dir / f"informe-{today.isoformat()}.md"
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")

    copies = []
    for source in sources:
        text = source.read_text(encoding="utf-8-sig")
        header = text.splitlines()[0] if text else ""
        delimiter = ";" if header.count(";") >= header.count(",") else ","
        rows = list(csv.DictReader(text.splitlines(), delimiter=delimiter))
        columns = [c for c in CSV_COLUMNS if c not in TEXT_COLUMNS]
        copy = calibration_dir / f"{source.stem}-sin-texto.csv"
        with copy.open("w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=columns, delimiter=";", extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
        copies.append(copy)
    return thresholds, report, copies
