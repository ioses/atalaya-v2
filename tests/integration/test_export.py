"""Exportación a Markdown y PDF (T077; Historia 5, escenario 10; FR-035;
contracts/report-export.md).

El PDF se genera de verdad con WeasyPrint y se lee con pypdf: todas las afirmaciones, citas y la
fecha de corte del Markdown tienen que estar también en el texto extraído del PDF.
"""

from __future__ import annotations

import io
import re
import unicodedata

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pypdf import PdfReader
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from atalaya.db.models import Citation, Claim, Report, ReportStatus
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
