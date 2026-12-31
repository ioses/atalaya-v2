"""Rutas de los escenarios 2×2 (T074; contracts/http-routes.md, "Drivers y escenarios").

Los servicios validan antes de cambiar nada: un 422 no deja cambios a medias. Las ediciones de
un escenario devuelven su fragmento HTMX; sin HTMX, vuelven a la vista del conjunto.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy.orm import Session
from starlette.datastructures import FormData

from atalaya.analysis.scenarios import (
    InvalidScenarioSet,
    ScenarioEdit,
    ScenarioService,
    ScenarioSetEdit,
    edit_scenario_set,
)
from atalaya.analysis.translations import translate_set
from atalaya.db.models import (
    Scenario,
    ScenarioAssumption,
    ScenarioSet,
    ScenarioSignpost,
    Topic,
)
from atalaya.db.session import get_session
from atalaya.i18n import N_, Message
from atalaya.llm.factory import build_router
from atalaya.llm.router import ModelUnavailableError
from atalaya.web.templating import render

router = APIRouter()
SessionDep = Annotated[Session, Depends(get_session)]
SET_EDIT_FIELDS = (
    "focal_question",
    "axis_a_pole_1",
    "axis_a_pole_2",
    "axis_b_pole_1",
    "axis_b_pole_2",
    "axis_a_label",
    "axis_b_label",
)
EDIT_FIELDS = (
    "name",
    "narrative",
    "logic",
    "implications",
    "plausibility",
    "plausibility_justification",
)


def _text(form: FormData, name: str) -> str:
    value = form.get(name, "")
    return value if isinstance(value, str) else ""


def _get[T](session: Session, model: type[T], item_id: int) -> T:
    item = session.get(model, item_id)
    if item is None:
        raise HTTPException(status_code=404)
    return item


def _set_page(
    request: Request,
    session: Session,
    scenario_set: ScenarioSet,
    errors: dict[str, Message] | None = None,
    status_code: int = 200,
) -> HTMLResponse:
    topic = session.get(Topic, scenario_set.topic_id)
    cells = {(s.pole_a, s.pole_b): s for s in scenario_set.scenarios}
    return render(
        request,
        "scenarios/set.html",
        {
            "scenario_set": scenario_set,
            "topic": topic,
            "cells": cells,
            "errors": errors or {},
            "scenario_errors": {},
        },
        status_code=status_code,
    )


def _scenario_response(
    request: Request,
    scenario: Scenario,
    errors: dict[str, Message] | None = None,
    status_code: int = 200,
) -> Response:
    if request.headers.get("HX-Request") == "true" or errors:
        return render(
            request,
            "scenarios/_scenario.html",
            {"scenario": scenario, "scenario_errors": errors or {}},
            status_code=status_code,
        )
    return RedirectResponse(
        f"/scenario-sets/{scenario.set_id}#scenario-{scenario.id}", status_code=303
    )


@router.get("/scenario-sets/{set_id}", response_class=HTMLResponse)
def show_scenario_set(request: Request, set_id: int, session: SessionDep) -> HTMLResponse:
    return _set_page(request, session, _get(session, ScenarioSet, set_id))


@router.post("/scenario-sets/{set_id}")
async def edit_set(request: Request, set_id: int, session: SessionDep) -> Response:
    """Corrige la pregunta focal y los polos de un conjunto en borrador."""
    scenario_set: ScenarioSet = _get(session, ScenarioSet, set_id)
    form = await request.form()
    try:
        edit_scenario_set(
            session,
            scenario_set,
            ScenarioSetEdit(**{f: _text(form, f) for f in SET_EDIT_FIELDS}),
        )
    except InvalidScenarioSet as exc:
        return _set_page(request, session, scenario_set, exc.errors, 422)
    session.commit()
    return RedirectResponse(f"/scenario-sets/{scenario_set.id}", status_code=303)


@router.post("/scenario-sets/{set_id}/generate")
def generate_scenarios(request: Request, set_id: int, session: SessionDep) -> Response:
    scenario_set: ScenarioSet = _get(session, ScenarioSet, set_id)
    try:
        model_router = build_router(
            session, request.app.state.settings, request.app.state.anthropic_client
        )
        ScenarioService(session).generate(scenario_set, model_router)
    except InvalidScenarioSet as exc:
        return _set_page(request, session, scenario_set, exc.errors, 422)
    except ModelUnavailableError as exc:
        # La llamada fallida queda registrada en model_calls; no se guarda ningún escenario.
        session.commit()
        session.refresh(scenario_set)
        message = Message(
            N_("No se han podido generar los escenarios: %(error)s. No se ha guardado nada."),
            {"error": str(exc)},
        )
        return _set_page(request, session, scenario_set, {"generate": message}, 503)
    session.commit()
    return RedirectResponse(f"/scenario-sets/{scenario_set.id}", status_code=303)


@router.post("/scenario-sets/{set_id}/translations")
async def translate_scenario_set(request: Request, set_id: int, session: SessionDep) -> Response:
    """Traduce un conjunto validado a otro idioma, como borrador que revisa el analista (T087)."""
    scenario_set: ScenarioSet = _get(session, ScenarioSet, set_id)
    form = await request.form()
    try:
        model_router = build_router(
            session, request.app.state.settings, request.app.state.anthropic_client
        )
        translation = translate_set(session, scenario_set, _text(form, "language"), model_router)
    except InvalidScenarioSet as exc:
        return _set_page(request, session, scenario_set, exc.errors, 422)
    except ModelUnavailableError as exc:
        # La llamada fallida queda registrada en model_calls; no se guarda ninguna traducción.
        session.commit()
        session.refresh(scenario_set)
        message = Message(
            N_("No se ha podido traducir el conjunto: %(error)s. No se ha guardado nada."),
            {"error": str(exc)},
        )
        return _set_page(request, session, scenario_set, {"translate": message}, 503)
    session.commit()
    return RedirectResponse(f"/scenario-sets/{translation.id}", status_code=303)


@router.post("/scenario-sets/{set_id}/validate")
def validate_scenario_set(request: Request, set_id: int, session: SessionDep) -> Response:
    scenario_set: ScenarioSet = _get(session, ScenarioSet, set_id)
    try:
        ScenarioService(session).validate(scenario_set)
    except InvalidScenarioSet as exc:
        return _set_page(request, session, scenario_set, exc.errors, 422)
    session.commit()
    return RedirectResponse(f"/scenario-sets/{scenario_set.id}", status_code=303)


@router.post("/scenarios/{scenario_id}")
async def edit_scenario(request: Request, scenario_id: int, session: SessionDep) -> Response:
    scenario: Scenario = _get(session, Scenario, scenario_id)
    form = await request.form()
    try:
        ScenarioService(session).edit(
            scenario, ScenarioEdit(**{f: _text(form, f) for f in EDIT_FIELDS})
        )
    except InvalidScenarioSet as exc:
        return _scenario_response(request, scenario, exc.errors, 422)
    session.commit()
    return _scenario_response(request, scenario)


@router.post("/scenarios/{scenario_id}/assumptions")
async def add_assumption(request: Request, scenario_id: int, session: SessionDep) -> Response:
    scenario: Scenario = _get(session, Scenario, scenario_id)
    form = await request.form()
    try:
        ScenarioService(session).add_assumption(
            scenario, _text(form, "text"), _text(form, "confidence")
        )
    except InvalidScenarioSet as exc:
        return _scenario_response(request, scenario, exc.errors, 422)
    session.commit()
    return _scenario_response(request, scenario)


@router.post("/scenarios/{scenario_id}/signposts")
async def add_signpost(request: Request, scenario_id: int, session: SessionDep) -> Response:
    scenario: Scenario = _get(session, Scenario, scenario_id)
    form = await request.form()
    try:
        ScenarioService(session).add_signpost(
            scenario,
            _text(form, "observable"),
            _text(form, "threshold"),
            _text(form, "tracking_source"),
        )
    except InvalidScenarioSet as exc:
        return _scenario_response(request, scenario, exc.errors, 422)
    session.commit()
    return _scenario_response(request, scenario)


@router.delete("/assumptions/{assumption_id}")
def delete_assumption(request: Request, assumption_id: int, session: SessionDep) -> Response:
    assumption: ScenarioAssumption = _get(session, ScenarioAssumption, assumption_id)
    scenario = assumption.scenario
    try:
        ScenarioService(session).delete_assumption(assumption)
    except InvalidScenarioSet as exc:
        return _scenario_response(request, scenario, exc.errors, 422)
    session.commit()
    return _scenario_response(request, scenario)


@router.post("/signposts/{signpost_id}/key")
async def set_signpost_key(request: Request, signpost_id: int, session: SessionDep) -> Response:
    """Marca (`key` no vacío) o desmarca un indicador como clave."""
    signpost: ScenarioSignpost = _get(session, ScenarioSignpost, signpost_id)
    scenario = signpost.scenario
    form = await request.form()
    try:
        ScenarioService(session).set_key(signpost, bool(_text(form, "key").strip()))
    except InvalidScenarioSet as exc:
        return _scenario_response(request, scenario, exc.errors, 422)
    session.commit()
    return _scenario_response(request, scenario)


@router.delete("/signposts/{signpost_id}")
def delete_signpost(request: Request, signpost_id: int, session: SessionDep) -> Response:
    signpost: ScenarioSignpost = _get(session, ScenarioSignpost, signpost_id)
    scenario = signpost.scenario
    try:
        ScenarioService(session).delete_signpost(signpost)
    except InvalidScenarioSet as exc:
        return _scenario_response(request, scenario, exc.errors, 422)
    session.commit()
    return _scenario_response(request, scenario)
