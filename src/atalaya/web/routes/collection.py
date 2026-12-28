"""Rutas de recogida (T050; contracts/http-routes.md, "Recogida y señales")."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from atalaya.config import Settings
from atalaya.db.models import (
    CollectionKind,
    CollectionRun,
    Document,
    DocumentTopic,
    Topic,
)
from atalaya.db.session import get_session
from atalaya.ingest.collector import CollectionInProgress, Collector
from atalaya.ingest.connectors.base import build_http_client
from atalaya.web.templating import render

router = APIRouter()
SessionDep = Annotated[Session, Depends(get_session)]
DOCUMENTS_PAGE_SIZE = 500


def _get_topic(session: Session, topic_id: int) -> Topic:
    topic = session.get(Topic, topic_id)
    if topic is None:
        raise HTTPException(status_code=404)
    return topic


@router.post("/topics/{topic_id}/collect")
def collect(request: Request, topic_id: int, session: SessionDep) -> RedirectResponse:
    topic = _get_topic(session, topic_id)
    settings: Settings = request.app.state.settings
    with build_http_client() as http:
        try:
            collector = Collector(
                session, settings, http, llm_client=request.app.state.anthropic_client
            )
            run = collector.collect_topic(topic, CollectionKind.MANUAL)
        except CollectionInProgress as exc:
            session.rollback()
            raise HTTPException(
                status_code=409, detail="Ya hay una recogida en curso para este tema"
            ) from exc
    session.commit()
    return RedirectResponse(f"/topics/{topic_id}/runs/{run.id}", status_code=303)


@router.get("/topics/{topic_id}/runs/{run_id}", response_class=HTMLResponse)
def show_run(request: Request, topic_id: int, run_id: int, session: SessionDep) -> HTMLResponse:
    topic = _get_topic(session, topic_id)
    run = session.get(CollectionRun, run_id)
    if run is None or run.topic_id != topic.id:
        raise HTTPException(status_code=404)
    return render(request, "collection/run.html", {"topic": topic, "run": run})


@router.get("/topics/{topic_id}/documents", response_class=HTMLResponse)
def list_documents(request: Request, topic_id: int, session: SessionDep) -> HTMLResponse:
    topic = _get_topic(session, topic_id)
    rows = session.execute(
        select(Document, DocumentTopic.matched_keywords)
        .join(DocumentTopic, DocumentTopic.document_id == Document.id)
        .where(DocumentTopic.topic_id == topic.id)
        .order_by(Document.published_at.desc().nulls_last(), Document.id.desc())
        .limit(DOCUMENTS_PAGE_SIZE)
    ).all()
    return render(request, "collection/documents.html", {"topic": topic, "rows": rows})
