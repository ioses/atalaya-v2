"""Rutas de los informes trazables (T086; contracts/http-routes.md, "Informes").

Ninguna ruta acepta texto de cita: un campo `quote` se ignora; las citas llegan como
identificadores de frase y el servidor copia el texto. Las ediciones con frases inválidas se
aceptan y dejan el informe bloqueado con el fallo visible. Exportar vuelve a verificar.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy.orm import Session
from starlette.datastructures import FormData

from atalaya.db.models import (
    Claim,
    ClaimSection,
    Document,
    DocumentTopic,
    Report,
    ReportSnapshot,
    ReportStatus,
    Topic,
)
from atalaya.db.session import get_session
from atalaya.i18n import N_, Message
from atalaya.llm.factory import build_router
from atalaya.llm.router import ModelUnavailableError
from atalaya.reports.editing import ClaimEditor, ClaimInput, InvalidClaim
from atalaya.reports.export import document as export_document
from atalaya.reports.export.markdown import render_markdown
from atalaya.reports.export.pdf import render_pdf
from atalaya.reports.generator import InvalidReportRequest, ReportGenerator, ReportRequest
from atalaya.reports.verification import (
    latest_failures,
    live_claims,
    pending_review_documents,
    verify_report,
)
from atalaya.web.templating import render

router = APIRouter()
SessionDep = Annotated[Session, Depends(get_session)]
CLAIM_FIELDS = ("text", "kind", "confidence", "citations")
# La nota metodológica siempre tiene contenido del sistema: no cuenta como sección vacía.
WARN_EMPTY = [s for s in ClaimSection if s != ClaimSection.METHODOLOGY]


def _text(form: FormData, name: str) -> str:
    value = form.get(name, "")
    return value if isinstance(value, str) else ""


def _get[T](session: Session, model: type[T], item_id: int) -> T:
    item = session.get(model, item_id)
    if item is None:
        raise HTTPException(status_code=404)
    return item


def _context(session: Session, report: Report) -> dict[str, Any]:
    claims = live_claims(report)
    failures = latest_failures(session, report)
    by_claim: dict[int, list[dict[str, object]]] = defaultdict(list)
    for f in failures:
        by_claim[int(str(f["claim_id"]))].append(f)
    sections = {s: [c for c in claims if c.section == s] for s in ClaimSection}
    snapshot = session.get(ReportSnapshot, report.snapshot_id) if report.snapshot_id else None
    return {
        "report": report,
        "topic": report.topic,
        "sections": sections,
        "failures": failures,
        "failures_by_claim": by_claim,
        "claims_by_id": {c.id: c for c in report.claims},
        "empty_sections": [s for s in WARN_EMPTY if not sections[s]],
        "words": report.word_count,
        "snapshot": snapshot.payload if snapshot else {},
        "claim_errors": {},
        "add_errors": {},
    }


def _report_page(
    request: Request, session: Session, report: Report, status_code: int = 200, **extra: Any
) -> HTMLResponse:
    settings = request.app.state.settings
    context = _context(session, report) | {
        "min_words": settings.report_min_words,
        "max_words": settings.report_max_words,
    }
    context.update(extra)
    template = (
        "reports/_body.html"
        if request.headers.get("HX-Request") == "true"
        else "reports/detail.html"
    )
    return render(request, template, context, status_code=status_code)


def _after_change(request: Request, session: Session, report: Report) -> Response:
    session.commit()
    if request.headers.get("HX-Request") == "true":
        return _report_page(request, session, report)
    return RedirectResponse(f"/reports/{report.id}", status_code=303)


# --- Generación ---------------------------------------------------------------------------


@router.post("/topics/{topic_id}/reports")
async def create_report(request: Request, topic_id: int, session: SessionDep) -> Response:
    topic: Topic = _get(session, Topic, topic_id)
    form = await request.form()
    data = ReportRequest(
        scenario_set_id=_text(form, "scenario_set_id"),
        language=_text(form, "language"),
        cutoff=_text(form, "cutoff"),
    )
    settings = request.app.state.settings
    generator = ReportGenerator(session, settings)
    now = datetime.now(UTC)
    try:
        generator.validate(topic, data, now)  # sin llamar al modelo
        model_router = build_router(session, settings, request.app.state.anthropic_client)
        report = generator.generate(topic, data, model_router, now)
    except InvalidReportRequest as exc:
        return render(
            request, "reports/not_generated.html", {"topic": topic, "errors": exc.errors}, 422
        )
    except ModelUnavailableError as exc:
        # La llamada fallida queda registrada en model_calls; no se guarda ningún informe.
        session.commit()
        message = Message(
            N_("No se ha podido generar el informe: %(error)s. No se ha guardado nada."),
            {"error": str(exc)},
        )
        return render(
            request,
            "reports/not_generated.html",
            {"topic": topic, "errors": {"model": message}},
            503,
        )
    session.commit()
    return RedirectResponse(f"/reports/{report.id}", status_code=303)


# --- Vistas -------------------------------------------------------------------------------


@router.get("/reports/{report_id}", response_class=HTMLResponse)
def show_report(request: Request, report_id: int, session: SessionDep) -> HTMLResponse:
    return _report_page(request, session, _get(session, Report, report_id))


@router.get("/reports/{report_id}/snapshot", response_class=HTMLResponse)
def show_snapshot(request: Request, report_id: int, session: SessionDep) -> HTMLResponse:
    report: Report = _get(session, Report, report_id)
    snapshot = session.get(ReportSnapshot, report.snapshot_id) if report.snapshot_id else None
    if snapshot is None:
        raise HTTPException(status_code=404)
    return render(request, "reports/snapshot.html", {"report": report, "snapshot": snapshot})


@router.get("/documents/{document_id}", response_class=HTMLResponse)
def show_document_for_report(
    request: Request, document_id: int, for_report: int, session: SessionDep
) -> HTMLResponse:
    """Frases numeradas de un documento citable en el informe: del tema, recogido en la fecha
    de corte o antes y sin evidencia pendiente de revisión."""
    report: Report = _get(session, Report, for_report)
    document: Document = _get(session, Document, document_id)
    in_topic = session.get(DocumentTopic, (document.id, report.topic_id)) is not None
    citable = (
        in_topic
        and document.retrieved_at <= report.cutoff_at
        and document.id not in pending_review_documents(session, report.topic_id)
    )
    segments = [
        (f"D{document.id}.S{s.idx}", document.content[s.start_char : s.end_char])
        for s in document.segments
    ]
    return render(
        request,
        "reports/document.html",
        {"report": report, "document": document, "segments": segments, "citable": citable},
        status_code=200 if citable else 404,
    )


# --- Edición ------------------------------------------------------------------------------


def _claim_input(form: FormData, with_section: bool = False) -> ClaimInput:
    return ClaimInput(
        **{f: _text(form, f) for f in CLAIM_FIELDS},
        section=_text(form, "section") if with_section else "",
    )


@router.post("/claims/{claim_id}")
async def edit_claim(request: Request, claim_id: int, session: SessionDep) -> Response:
    claim: Claim = _get(session, Claim, claim_id)
    report = claim.report
    form = await request.form()  # un campo `quote` se ignora: nunca se lee
    try:
        ClaimEditor(session, request.app.state.settings).edit(claim, _claim_input(form))
    except InvalidClaim as exc:
        return _report_page(request, session, report, 422, claim_errors={claim_id: exc.errors})
    return _after_change(request, session, report)


@router.delete("/claims/{claim_id}")
def delete_claim(request: Request, claim_id: int, session: SessionDep) -> Response:
    claim: Claim = _get(session, Claim, claim_id)
    ClaimEditor(session, request.app.state.settings).delete(claim)
    return _after_change(request, session, claim.report)


@router.post("/reports/{report_id}/claims")
async def add_claim(request: Request, report_id: int, session: SessionDep) -> Response:
    report: Report = _get(session, Report, report_id)
    form = await request.form()
    try:
        ClaimEditor(session, request.app.state.settings).add(
            report, _claim_input(form, with_section=True)
        )
    except InvalidClaim as exc:
        return _report_page(request, session, report, 422, add_errors=exc.errors)
    return _after_change(request, session, report)


def _attachment(name: str) -> str:
    return f'attachment; filename="{name}"'


# --- Exportación --------------------------------------------------------------------------


def _export(request: Request, session: Session, report: Report) -> export_document.ExportDocument:
    """Vuelve a verificar; si falla, el informe queda bloqueado y se responde 409."""
    failures = verify_report(session, report, request.app.state.settings)
    if failures:
        session.commit()
        raise HTTPException(
            status_code=409,
            detail="El informe no supera la verificación: corrígelo antes de exportarlo.",
        )
    doc = export_document.build(session, report)
    report.status = ReportStatus.EXPORTED
    return doc


@router.get("/reports/{report_id}/export.md")
def export_markdown(request: Request, report_id: int, session: SessionDep) -> Response:
    report: Report = _get(session, Report, report_id)
    if report.status not in (ReportStatus.VERIFIED, ReportStatus.EXPORTED):
        raise HTTPException(status_code=409, detail="El informe no está verificado.")
    doc = _export(request, session, report)
    body = render_markdown(doc)
    session.commit()
    return Response(
        body,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": _attachment(export_document.filename(report, "md"))},
    )


@router.get("/reports/{report_id}/export.pdf")
def export_pdf(request: Request, report_id: int, session: SessionDep) -> Response:
    report: Report = _get(session, Report, report_id)
    if report.status not in (ReportStatus.VERIFIED, ReportStatus.EXPORTED):
        raise HTTPException(status_code=409, detail="El informe no está verificado.")
    doc = _export(request, session, report)
    body = render_pdf(doc)
    session.commit()
    return Response(
        body,
        media_type="application/pdf",
        headers={"Content-Disposition": _attachment(export_document.filename(report, "pdf"))},
    )
