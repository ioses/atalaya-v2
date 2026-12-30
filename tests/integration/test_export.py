"""Exportación a Markdown y PDF (T077; Historia 5, escenario 10; FR-035;
contracts/report-export.md).

El PDF se genera de verdad con WeasyPrint y se lee con pypdf: todas las afirmaciones, citas y la
fecha de corte del Markdown tienen que estar también en el texto extraído del PDF.
"""

from __future__ import annotations

import io
import re
import unicodedata

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pypdf import PdfReader
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from atalaya.db.models import (
    Citation,
    Claim,
    Reliability,
    Report,
    ReportSnapshot,
    ReportSnapshotAddendum,
    ReportStatus,
)
from atalaya.reports.snapshot import source_reliability
from tests.conftest import AnthropicMock
from tests.integration.us5_helpers import CUTOFF, ReportWorld, claim, generated, good_claims, sid


def _flat(value: str) -> str:
    """Texto comparable: NFKC (ligaduras), sin espacios ni saltos de línea."""
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", value))


def _report_texts(session: Session, report: Report) -> tuple[list[str], list[str]]:
    session.expire_all()
    claims = session.scalars(
        select(Claim).where(Claim.report_id == report.id, Claim.deleted_at.is_(None))
    ).all()
    quotes = [c.quote for cl in claims for c in cl.citations]
    return [c.text for c in claims], quotes


def test_markdown_y_pdf_tienen_las_mismas_afirmaciones_citas_y_fecha_de_corte(
    app: FastAPI,
    client: TestClient,
    db_session: Session,
    csrf_token: str,
    anthropic_mock: AnthropicMock,
) -> None:
    w = ReportWorld(db_session)
    claims = [
        *good_claims(w),
        claim(
            "implications",
            "Las administraciones tendrán que auditar sus sistemas.",
            "trend",
            [[sid(w.d3, 1), sid(w.d3, 2)]],
        ),
    ]
    report = generated(app, client, w, csrf_token, anthropic_mock, claims)
    assert report.status == ReportStatus.VERIFIED
    texts, quotes = _report_texts(db_session, report)
    cutoff = CUTOFF.strftime("%Y-%m-%d %H:%M")

    md = client.get(f"/reports/{report.id}/export.md")
    assert md.status_code == 200
    assert md.headers["content-type"].startswith("text/markdown")
    assert re.search(
        r'filename="informe-[a-z0-9-]+-es-\d{4}-\d{2}-\d{2}\.md"', md.headers["content-disposition"]
    )
    body = md.text
    assert cutoff in body
    for t in texts:
        assert t in body, t
    for q in quotes:
        assert f'"{q}"' in body, q
    assert w.d3.url in body
    assert "Juicio" in body and "confianza media" in body
    assert w.sources[1].name in body  # fuente degradada en la nota metodológica
    assert "Mundo 21" in body and "Justificación de Mundo 21." in body

    pdf = client.get(f"/reports/{report.id}/export.pdf")
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")
    reader = PdfReader(io.BytesIO(pdf.content))
    extracted = _flat("".join(page.extract_text() or "" for page in reader.pages))
    assert _flat(cutoff) in extracted
    for t in texts:
        assert _flat(t) in extracted, t
    for q in quotes:
        assert _flat(q) in extracted, q

    db_session.expire_all()
    fresh = db_session.get(Report, report.id)
    assert fresh is not None and fresh.status == ReportStatus.EXPORTED


def test_los_avisos_no_impiden_exportar_y_la_marca_del_analista_se_exporta(
    app: FastAPI,
    client: TestClient,
    db_session: Session,
    csrf_token: str,
    anthropic_mock: AnthropicMock,
) -> None:
    w = ReportWorld(db_session)
    report = generated(app, client, w, csrf_token, anthropic_mock)
    client.post(
        f"/reports/{report.id}/claims",
        data={
            "csrf_token": csrf_token,
            "section": "implications",
            "kind": "fact",
            "confidence": "",
            "text": "Se recomiendan auditorías externas.",
            "citations": sid(w.d3, 2),
        },
    )
    md = client.get(f"/reports/{report.id}/export.md")
    assert md.status_code == 200  # pocas palabras y secciones vacías: solo avisos
    assert "Se recomiendan auditorías externas. (analista)" in md.text


def test_exportar_un_informe_bloqueado_devuelve_409(
    app: FastAPI,
    client: TestClient,
    db_session: Session,
    csrf_token: str,
    anthropic_mock: AnthropicMock,
) -> None:
    w = ReportWorld(db_session)
    bad = claim("implications", "Sin respaldo.", "fact", [["D999999.S1"]])
    report = generated(app, client, w, csrf_token, anthropic_mock, [*good_claims(w), bad])
    assert report.status == ReportStatus.BLOCKED
    assert client.get(f"/reports/{report.id}/export.md").status_code == 409
    assert client.get(f"/reports/{report.id}/export.pdf").status_code == 409


def test_la_exportacion_vuelve_a_verificar(
    app: FastAPI,
    client: TestClient,
    db_session: Session,
    csrf_token: str,
    anthropic_mock: AnthropicMock,
) -> None:
    w = ReportWorld(db_session)
    report = generated(app, client, w, csrf_token, anthropic_mock)
    assert report.status == ReportStatus.VERIFIED
    # Un dato alterado fuera de la aplicación: la cita ya no coincide con el documento.
    citation_id = db_session.scalar(
        select(Citation.id).join(Claim).where(Claim.report_id == report.id).limit(1)
    )
    db_session.execute(
        text(
            "UPDATE citations SET quote = 'Texto alterado fuera de la aplicación.' WHERE id = :id"
        ),
        {"id": citation_id},
    )
    db_session.flush()

    assert client.get(f"/reports/{report.id}/export.md").status_code == 409
    db_session.expire_all()
    fresh = db_session.get(Report, report.id)
    assert fresh is not None and fresh.status == ReportStatus.BLOCKED


def test_notas_con_valoracion_admiralty_y_sin_lineas_en_blanco_sobrantes(
    app: FastAPI,
    client: TestClient,
    db_session: Session,
    csrf_token: str,
    anthropic_mock: AnthropicMock,
) -> None:
    """Cada nota lleva la fiabilidad de la fuente y la credibilidad de la señal ("[C4]"); un
    documento que no es evidencia de ninguna señal del informe lleva credibilidad 6 (no se
    puede juzgar)."""
    w = ReportWorld(db_session)
    w.sources[1].reliability = Reliability.C
    w.sig_b.credibility = 4
    loose = w.doc(
        ["Un documento del tema que no apoya ninguna señal aceptada."], source=0, days_ago=4
    )
    db_session.flush()
    report = generated(app, client, w, csrf_token, anthropic_mock)
    client.post(
        f"/reports/{report.id}/claims",
        data={
            "csrf_token": csrf_token,
            "section": "implications",
            "kind": "fact",
            "confidence": "",
            "text": "Hay documentos del tema fuera de las señales.",
            "citations": sid(loose, 1),
        },
    )

    md = client.get(f"/reports/{report.id}/export.md").text
    d1 = next(line for line in md.splitlines() if line.startswith("[^") and w.d1.url in line)
    d3 = next(line for line in md.splitlines() if line.startswith("[^") and w.d3.url in line)
    free = next(line for line in md.splitlines() if line.startswith("[^") and loose.url in line)
    assert f"{w.sources[0].name} [B2]," in d1
    assert f"{w.sources[1].name} [C4]," in d3
    assert f"{w.sources[0].name} [B6]," in free
    assert "\n\n\n" not in md

    pdf = client.get(f"/reports/{report.id}/export.pdf")
    extracted = _flat(
        "".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(pdf.content)).pages)
    )
    assert _flat(f"{w.sources[1].name} [C4]") in extracted
    assert _flat(f"{w.sources[0].name} [B6]") in extracted


def test_la_fiabilidad_de_la_fuente_queda_en_la_instantanea(
    app: FastAPI,
    client: TestClient,
    db_session: Session,
    csrf_token: str,
    anthropic_mock: AnthropicMock,
) -> None:
    """Cambiar después la fiabilidad de una fuente no altera un informe ya generado."""
    w = ReportWorld(db_session)
    report = generated(app, client, w, csrf_token, anthropic_mock)
    snapshot = db_session.get(ReportSnapshot, report.snapshot_id)
    assert snapshot is not None
    assert snapshot.payload["source_reliability"] == {
        str(w.sources[0].id): "B",
        str(w.sources[1].id): "B",
    }

    w.sources[1].reliability = Reliability.E
    db_session.flush()
    md = client.get(f"/reports/{report.id}/export.md").text
    d3 = next(line for line in md.splitlines() if line.startswith("[^") and w.d3.url in line)
    assert f"{w.sources[1].name} [B2]," in d3
    source_line = next(
        line for line in md.splitlines() if line.startswith("- ") and w.d3.url in line
    )
    assert source_line.endswith("fiabilidad: B")


def test_anexo_de_la_instantanea_para_informes_anteriores(
    db_session: Session,
) -> None:
    """Una instantánea sin la fiabilidad (informes generados antes de guardarla) la toma de su
    anexo, en el que solo se puede insertar."""
    w = ReportWorld(db_session)
    report = Report(
        topic_id=w.topic.id,
        scenario_set_id=w.scenario_set.id,
        language="es",
        cutoff_at=CUTOFF,
        status=ReportStatus.VERIFIED,
    )
    db_session.add(report)
    db_session.flush()
    snapshot = ReportSnapshot(report_id=report.id, payload={"signals": []})
    db_session.add(snapshot)
    db_session.flush()
    assert source_reliability(db_session, snapshot) == {}
    addendum = ReportSnapshotAddendum(
        snapshot_id=snapshot.id,
        key="source_reliability",
        value={str(w.sources[0].id): "A"},
        reason="Rellenado con el valor vigente.",
    )
    db_session.add(addendum)
    db_session.flush()
    assert source_reliability(db_session, snapshot) == {w.sources[0].id: "A"}

    with pytest.raises(DBAPIError), db_session.begin_nested():
        db_session.execute(
            text("UPDATE report_snapshot_addenda SET value = '{}'::jsonb WHERE id = :id"),
            {"id": addendum.id},
        )


def test_el_texto_del_sistema_sale_en_el_idioma_del_informe(
    app: FastAPI,
    client: TestClient,
    db_session: Session,
    csrf_token: str,
    anthropic_mock: AnthropicMock,
) -> None:
    """Títulos, marcas y nota metodológica salen en inglés en un informe en inglés, aunque la
    interfaz esté en español (T087)."""
    w = ReportWorld(db_session)
    english = [
        claim("summary", "Brussels unveiled the regulation.", "fact", [[sid(w.d1, 1)]]),
        claim("drivers", "Regulatory pressure dominates.", "judgment", confidence="high"),
    ]
    report = generated(app, client, w, csrf_token, anthropic_mock, english, language="en")
    md = client.get(f"/reports/{report.id}/export.md").text
    for expected in (
        "## Executive summary",
        "## Methodological note",
        "## Signposts to watch",
        "**Judgment (high confidence):**",
        "Evidence cut-off date",
        "Method: 2×2 scenarios",
        "Degraded sources when the report was generated",
        "Scenario validated by the analyst; it is a hypothesis, not a forecast.",
    ):
        assert expected in md, expected
    for spanish in ("Resumen ejecutivo", "Nota metodológica", "Juicio", "Fecha de corte"):
        assert spanish not in md, spanish
