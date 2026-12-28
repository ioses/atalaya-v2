"""Rutas de temas (T035; contracts/http-routes.md, "Temas y fuentes")."""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.datastructures import FormData

from atalaya.db.models import (
    CollectionRun,
    Document,
    DocumentTopic,
    Signal,
    SignalStatus,
    Source,
    SourceStatus,
    Topic,
)
from atalaya.db.session import get_session
from atalaya.topics.service import InvalidInput, TopicInput, create_topic, update_topic
from atalaya.web.templating import render

router = APIRouter()
SessionDep = Annotated[Session, Depends(get_session)]
RECENT_RUNS = 10
DOMINANCE_PERCENT = 60  # FR-034


def _topic_input(form: FormData) -> TopicInput:
    def text(name: str) -> str:
        value = form.get(name, "")
        return value if isinstance(value, str) else ""

    source_ids = [int(v) for v in form.getlist("source_ids") if isinstance(v, str) and v.isdigit()]
    return TopicInput(
        name=text("name"),
        description=text("description"),
        regions=text("regions"),
        horizon_year=text("horizon_year"),
        initial_window_days=text("initial_window_days"),
        keywords_es=text("keywords_es"),
        keywords_en=text("keywords_en"),
        keywords_other=text("keywords_other"),
        source_ids=source_ids,
    )


def _values_from_topic(topic: Topic) -> dict[str, Any]:
    by_language: dict[str, list[str]] = defaultdict(list)
    for keyword in topic.keywords:
        by_language[keyword.language].append(keyword.term)
    other = [
        f"{lang}: {', '.join(terms)}"
        for lang, terms in sorted(by_language.items())
        if lang not in ("es", "en")
    ]
    return {
        "name": topic.name,
        "description": topic.description,
        "regions": ", ".join(topic.regions),
        "horizon_year": str(topic.horizon_year),
        "initial_window_days": str(topic.initial_window_days),
        "keywords_es": "\n".join(by_language["es"]),
        "keywords_en": "\n".join(by_language["en"]),
        "keywords_other": "\n".join(other),
        "source_ids": [s.id for s in topic.sources],
    }


def _get_topic(session: Session, topic_id: int) -> Topic:
    topic = session.get(Topic, topic_id)
    if topic is None:
        raise HTTPException(status_code=404)
    return topic


def _form_page(
    request: Request,
    session: Session,
    values: dict[str, Any],
    errors: dict[str, Any],
    action: str,
    status_code: int = 200,
) -> HTMLResponse:
    sources = session.scalars(select(Source).order_by(Source.name)).all()
    return render(
        request,
        "topics/form.html",
        {"values": values, "errors": errors, "action": action, "sources": sources},
        status_code=status_code,
    )


@router.get("/", response_class=HTMLResponse)
def list_topics(request: Request, session: SessionDep) -> HTMLResponse:
    topics = session.scalars(select(Topic).order_by(Topic.name)).all()
    return render(request, "topics/list.html", {"topics": topics})


@router.get("/topics/new", response_class=HTMLResponse)
def new_topic(request: Request, session: SessionDep) -> HTMLResponse:
    return _form_page(
        request, session, {"initial_window_days": "30", "source_ids": []}, {}, "/topics"
    )


@router.post("/topics")
async def post_topic(request: Request, session: SessionDep) -> Response:
    data = _topic_input(await request.form())
    try:
        topic = create_topic(session, data, date.today().year)
    except InvalidInput as exc:
        return _form_page(request, session, data.__dict__, exc.errors, "/topics", 422)
    session.commit()
    return RedirectResponse(f"/topics/{topic.id}", status_code=303)


@router.get("/topics/{topic_id}", response_class=HTMLResponse)
def show_topic(request: Request, topic_id: int, session: SessionDep) -> HTMLResponse:
    topic = _get_topic(session, topic_id)
    runs = session.scalars(
        select(CollectionRun)
        .where(CollectionRun.topic_id == topic.id)
        .order_by(CollectionRun.started_at.desc())
        .limit(RECENT_RUNS)
    ).all()
    return render(
        request,
        "topics/detail.html",
        {
            "topic": topic,
            "runs": runs,
            "dominant": dominant_source(session, topic),
            "degraded": [s for s in topic.sources if s.status == SourceStatus.DEGRADED],
            "pending_review": session.scalar(
                select(func.count())
                .select_from(Signal)
                .where(
                    Signal.topic_id == topic.id,
                    Signal.status == SignalStatus.ACCEPTED,
                    Signal.needs_review,
                )
            )
            or 0,
        },
    )


def dominant_source(session: Session, topic: Topic) -> tuple[str, int] | None:
    """Fuente que aporta más del 60 % de los documentos del tema (FR-034, SC-006)."""
    rows = session.execute(
        select(Source.name, func.count())
        .select_from(DocumentTopic)
        .join(Document, Document.id == DocumentTopic.document_id)
        .join(Source, Source.id == Document.source_id)
        .where(DocumentTopic.topic_id == topic.id)
        .group_by(Source.name)
        .order_by(func.count().desc(), Source.name)
    ).all()
    total = sum(count for _, count in rows)
    if not rows or rows[0][1] * 100 <= DOMINANCE_PERCENT * total:
        return None
    return rows[0][0], round(rows[0][1] * 100 / total)


@router.get("/topics/{topic_id}/edit", response_class=HTMLResponse)
def edit_topic(request: Request, topic_id: int, session: SessionDep) -> HTMLResponse:
    topic = _get_topic(session, topic_id)
    return _form_page(request, session, _values_from_topic(topic), {}, f"/topics/{topic_id}")


@router.post("/topics/{topic_id}")
async def post_edit_topic(request: Request, topic_id: int, session: SessionDep) -> Response:
    topic = _get_topic(session, topic_id)
    data = _topic_input(await request.form())
    try:
        update_topic(session, topic, data, date.today().year)
    except InvalidInput as exc:
        return _form_page(request, session, data.__dict__, exc.errors, f"/topics/{topic_id}", 422)
    session.commit()
    return RedirectResponse(f"/topics/{topic_id}", status_code=303)
