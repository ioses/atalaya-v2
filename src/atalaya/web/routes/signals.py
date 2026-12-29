"""Rutas de señales (T063; contracts/http-routes.md, "Recogida y señales").

El servicio valida antes de cambiar nada: un 422 no deja cambios a medias que deshacer.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.datastructures import FormData

from atalaya.db.models import Document, DocumentTopic, Signal, SignalStatus, Steep, Topic
from atalaya.db.session import get_session
from atalaya.signals.service import InvalidSignal, SignalService
from atalaya.web.templating import render

router = APIRouter()
SessionDep = Annotated[Session, Depends(get_session)]
STATUS_FILTERS = ("proposed", "accepted", "discarded", "review")
DOCUMENTS_FOR_FORM = 500


def _text(form: FormData, name: str) -> str:
    value = form.get(name, "")
    return value if isinstance(value, str) else ""


def _get_topic(session: Session, topic_id: int) -> Topic:
    topic = session.get(Topic, topic_id)
    if topic is None:
        raise HTTPException(status_code=404)
    return topic


def _get_signal(session: Session, signal_id: int) -> Signal:
    signal = session.get(Signal, signal_id)
    if signal is None:
        raise HTTPException(status_code=404)
    return signal


@router.get("/topics/{topic_id}/signals", response_class=HTMLResponse)
def list_signals(
    request: Request, topic_id: int, session: SessionDep, status: str = "proposed"
) -> HTMLResponse:
    topic = _get_topic(session, topic_id)
    if status not in STATUS_FILTERS:
        raise HTTPException(status_code=404)
    query = select(Signal).where(Signal.topic_id == topic.id)
    if status == "review":
        query = query.where(Signal.status == SignalStatus.ACCEPTED, Signal.needs_review)
    else:
        query = query.where(Signal.status == SignalStatus(status))
    signals = session.scalars(
        query.order_by(Signal.weak_candidate, Signal.created_at.desc(), Signal.id)
    ).all()
    return render(
        request,
        "signals/list.html",
        {"topic": topic, "signals": signals, "status": status, "filters": STATUS_FILTERS},
    )


@router.get("/signals/{signal_id}", response_class=HTMLResponse)
def show_signal(request: Request, signal_id: int, session: SessionDep) -> HTMLResponse:
    signal = _get_signal(session, signal_id)
    topic = _get_topic(session, signal.topic_id)
    return render(
        request,
        "signals/detail.html",
        {
            "signal": signal,
            "topic": topic,
            "errors": {},
            "title_quotes": _quotes(signal, signal.title_segment_ids),
            "justification_quotes": _quotes(signal, signal.justification_segment_ids),
        },
    )


def _quotes(signal: Signal, segment_ids: list[str]) -> list[tuple[str, str]]:
    """Texto literal de las frases citadas, copiado del documento guardado."""
    documents = {e.document_id: e.document for e in signal.evidence}
    quotes = []
    for segment_id in segment_ids:
        doc_part, _, idx_part = segment_id.removeprefix("D").partition(".S")
        document = documents.get(int(doc_part)) if doc_part.isdigit() else None
        if document is None:
            continue
        segment = next((s for s in document.segments if str(s.idx) == idx_part), None)
        if segment is not None:
            quotes.append((segment_id, document.content[segment.start_char : segment.end_char]))
    return quotes


def _decision_response(
    request: Request, signal: Signal, errors: dict[str, Any] | None = None, status_code: int = 200
) -> Response:
    """Fragmento HTMX con el estado y las acciones; sin HTMX, vuelve al detalle."""
    if request.headers.get("HX-Request") == "true" or errors:
        return render(
            request,
            "signals/_decision.html",
            {"signal": signal, "errors": errors or {}},
            status_code=status_code,
        )
    return RedirectResponse(f"/signals/{signal.id}", status_code=303)


@router.post("/signals/{signal_id}/accept")
async def accept_signal(request: Request, signal_id: int, session: SessionDep) -> Response:
    signal = _get_signal(session, signal_id)
    form = await request.form()
    try:
        SignalService(session, request.app.state.settings).accept(
            signal, _text(form, "credibility"), _text(form, "credibility_justification")
        )
    except InvalidSignal as exc:
        return _decision_response(request, signal, exc.errors, 422)
    session.commit()
    return _decision_response(request, signal)


@router.post("/signals/{signal_id}/credibility")
async def correct_credibility(request: Request, signal_id: int, session: SessionDep) -> Response:
    """Corrige la credibilidad de una señal aceptada con justificación del analista (FR-017b)."""
    signal = _get_signal(session, signal_id)
    form = await request.form()
    try:
        SignalService(session, request.app.state.settings).correct_credibility(
            signal, _text(form, "credibility"), _text(form, "credibility_justification")
        )
    except InvalidSignal as exc:
        return _decision_response(request, signal, exc.errors, 422)
    session.commit()
    return _decision_response(request, signal)


@router.post("/signals/{signal_id}/discard")
def discard_signal(request: Request, signal_id: int, session: SessionDep) -> Response:
    signal = _get_signal(session, signal_id)
    SignalService(session, request.app.state.settings).discard(signal)
    session.commit()
    return _decision_response(request, signal)


@router.post("/signals/{signal_id}/review")
async def review_signal(request: Request, signal_id: int, session: SessionDep) -> Response:
    signal = _get_signal(session, signal_id)
    form = await request.form()
    try:
        SignalService(session, request.app.state.settings).review(
            signal,
            _text(form, "action"),
            _text(form, "credibility"),
            _text(form, "credibility_justification"),
        )
    except InvalidSignal as exc:
        return _decision_response(request, signal, exc.errors, 422)
    session.commit()
    return _decision_response(request, signal)


def _new_signal_page(
    request: Request,
    session: Session,
    topic: Topic,
    values: dict[str, Any],
    errors: dict[str, Any],
    status_code: int = 200,
) -> HTMLResponse:
    documents = session.scalars(
        select(Document)
        .join(DocumentTopic, DocumentTopic.document_id == Document.id)
        .where(DocumentTopic.topic_id == topic.id)
        .order_by(Document.published_at.desc().nulls_last(), Document.id.desc())
        .limit(DOCUMENTS_FOR_FORM)
    ).all()
    return render(
        request,
        "signals/new.html",
        {
            "topic": topic,
            "documents": documents,
            "values": values,
            "errors": errors,
            "steep": [s.value for s in Steep],
        },
        status_code=status_code,
    )


@router.get("/topics/{topic_id}/signals/new", response_class=HTMLResponse)
def new_signal(request: Request, topic_id: int, session: SessionDep) -> HTMLResponse:
    topic = _get_topic(session, topic_id)
    return _new_signal_page(request, session, topic, {"document_ids": []}, {})


@router.post("/topics/{topic_id}/signals")
async def create_signal(request: Request, topic_id: int, session: SessionDep) -> Response:
    topic = _get_topic(session, topic_id)
    form = await request.form()
    document_ids = [
        int(v) for v in form.getlist("document_ids") if isinstance(v, str) and v.isdigit()
    ]
    values: dict[str, Any] = {
        name: _text(form, name)
        for name in ("title", "summary", "justification", "steep_primary", "credibility")
    }
    try:
        signal = SignalService(session, request.app.state.settings).create_by_analyst(
            topic, document_ids=document_ids, **values
        )
    except InvalidSignal as exc:
        values["document_ids"] = document_ids
        return _new_signal_page(request, session, topic, values, exc.errors, 422)
    session.commit()
    return RedirectResponse(f"/signals/{signal.id}", status_code=303)
