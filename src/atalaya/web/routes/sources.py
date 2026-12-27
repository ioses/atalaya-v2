"""Rutas de fuentes (T035; contracts/http-routes.md, "Temas y fuentes")."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.datastructures import FormData

from atalaya.db.models import Source
from atalaya.db.session import get_session
from atalaya.topics.service import InvalidInput, SourceInput, create_source, update_source
from atalaya.web.templating import render

router = APIRouter()
SessionDep = Annotated[Session, Depends(get_session)]


def _source_input(form: FormData) -> SourceInput:
    def text(name: str) -> str:
        value = form.get(name, "")
        return value if isinstance(value, str) else ""

    return SourceInput(
        name=text("name"),
        homepage_url=text("homepage_url"),
        channel=text("channel"),
        channel_url=text("channel_url"),
        api_mapping=text("api_mapping"),
        language=text("language"),
        license_status=text("license_status"),
        license=text("license"),
        reliability=text("reliability"),
        tos_confirmed=text("tos_confirmed") == "on",
    )


def _values_from_source(source: Source) -> dict[str, Any]:
    return {
        "name": source.name,
        "homepage_url": source.homepage_url,
        "channel": source.channel.value,
        "channel_url": source.channel_url,
        "api_mapping": json.dumps(source.api_mapping, ensure_ascii=False, indent=2)
        if source.api_mapping
        else "",
        "language": source.language,
        "license_status": source.license_status.value,
        "license": source.license or "",
        "reliability": source.reliability.value,
        "tos_confirmed": source.tos_confirmed_at is not None,
    }


def _get_source(session: Session, source_id: int) -> Source:
    source = session.get(Source, source_id)
    if source is None:
        raise HTTPException(status_code=404)
    return source


def _form_page(
    request: Request,
    values: dict[str, Any],
    errors: dict[str, Any],
    action: str,
    status_code: int = 200,
) -> HTMLResponse:
    return render(
        request,
        "sources/form.html",
        {"values": values, "errors": errors, "action": action},
        status_code=status_code,
    )


@router.get("/sources", response_class=HTMLResponse)
def list_sources(request: Request, session: SessionDep) -> HTMLResponse:
    sources = session.scalars(select(Source).order_by(Source.name)).all()
    return render(request, "sources/list.html", {"sources": sources})


@router.get("/sources/new", response_class=HTMLResponse)
def new_source(request: Request) -> HTMLResponse:
    return _form_page(request, {"license_status": "known", "channel": "rss"}, {}, "/sources")


@router.post("/sources")
async def post_source(request: Request, session: SessionDep) -> Response:
    form = await request.form()
    data = _source_input(form)
    try:
        create_source(session, data, datetime.now(UTC))
    except InvalidInput as exc:
        return _form_page(request, data.__dict__, exc.errors, "/sources", status_code=422)
    session.commit()
    return RedirectResponse("/sources", status_code=303)


@router.get("/sources/{source_id}/edit", response_class=HTMLResponse)
def edit_source(request: Request, source_id: int, session: SessionDep) -> HTMLResponse:
    source = _get_source(session, source_id)
    return _form_page(request, _values_from_source(source), {}, f"/sources/{source_id}")


@router.post("/sources/{source_id}")
async def post_edit_source(request: Request, source_id: int, session: SessionDep) -> Response:
    source = _get_source(session, source_id)
    data = _source_input(await request.form())
    try:
        update_source(session, source, data, datetime.now(UTC))
    except InvalidInput as exc:
        return _form_page(
            request, data.__dict__, exc.errors, f"/sources/{source_id}", status_code=422
        )
    session.commit()
    return RedirectResponse("/sources", status_code=303)
