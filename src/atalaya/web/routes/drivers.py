"""Rutas de drivers y de conjuntos de escenarios (T069; contracts/http-routes.md, "Drivers y
escenarios"). Los servicios validan antes de cambiar nada: un 422 no deja cambios a medias.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.datastructures import FormData

from atalaya.analysis.drivers import DriverEdit, DriverService, InvalidDriver, accepted_signals
from atalaya.analysis.scenarios import (
    InvalidScenarioSet,
    ScenarioSetInput,
    create_scenario_set,
)
from atalaya.db.models import Driver, DriverStatus, ScenarioSet, Topic
from atalaya.db.session import get_session
from atalaya.i18n import N_, Message
from atalaya.llm.factory import build_router
from atalaya.llm.router import ModelUnavailableError
from atalaya.web.templating import render

router = APIRouter()
SessionDep = Annotated[Session, Depends(get_session)]
STATUS_ORDER = (DriverStatus.VALIDATED, DriverStatus.PROPOSED, DriverStatus.REJECTED)
EDIT_FIELDS = (
    "name",
    "description",
    "impact",
    "impact_justification",
    "uncertainty",
    "uncertainty_justification",
)
SET_FIELDS = (
    "focal_question",
    "horizon_year",
    "axis_a_driver_id",
    "axis_b_driver_id",
    "axis_a_pole_1",
    "axis_a_pole_2",
    "axis_b_pole_1",
    "axis_b_pole_2",
)


def _text(form: FormData, name: str) -> str:
    value = form.get(name, "")
    return value if isinstance(value, str) else ""


def _get_topic(session: Session, topic_id: int) -> Topic:
    topic = session.get(Topic, topic_id)
    if topic is None:
        raise HTTPException(status_code=404)
    return topic


def _get_driver(session: Session, driver_id: int) -> Driver:
    driver = session.get(Driver, driver_id)
    if driver is None:
        raise HTTPException(status_code=404)
    return driver


def _drivers_page(
    request: Request,
    session: Session,
    topic: Topic,
    *,
    errors: dict[str, Message] | None = None,
    set_values: dict[str, str] | None = None,
    status_code: int = 200,
) -> HTMLResponse:
    drivers = list(
        session.scalars(select(Driver).where(Driver.topic_id == topic.id).order_by(Driver.id))
    )
    drivers.sort(key=lambda d: STATUS_ORDER.index(d.status))
    scenario_sets = session.scalars(
        select(ScenarioSet).where(ScenarioSet.topic_id == topic.id).order_by(ScenarioSet.id.desc())
    ).all()
    return render(
        request,
        "drivers/list.html",
        {
            "topic": topic,
            "drivers": drivers,
            "validated": [d for d in drivers if d.status == DriverStatus.VALIDATED],
            "accepted_count": len(accepted_signals(session, topic)),
            "scenario_sets": scenario_sets,
            "errors": errors or {},
            "set_values": set_values or {"horizon_year": str(topic.horizon_year)},
            "driver_errors": {},
        },
        status_code=status_code,
    )


@router.get("/topics/{topic_id}/drivers", response_class=HTMLResponse)
def list_drivers(request: Request, topic_id: int, session: SessionDep) -> HTMLResponse:
    return _drivers_page(request, session, _get_topic(session, topic_id))


@router.post("/topics/{topic_id}/drivers/propose")
def propose_drivers(request: Request, topic_id: int, session: SessionDep) -> Response:
    topic = _get_topic(session, topic_id)
    try:
        model_router = build_router(
            session, request.app.state.settings, request.app.state.anthropic_client
        )
        DriverService(session).propose(topic, model_router)
    except InvalidDriver as exc:
        return _drivers_page(request, session, topic, errors=exc.errors, status_code=422)
    except ModelUnavailableError as exc:
        # La llamada fallida queda registrada en model_calls; no se guarda ningún driver.
        session.commit()
        message = Message(
            N_("No se han podido proponer drivers: %(error)s. No se ha guardado nada."),
            {"error": str(exc)},
        )
        return _drivers_page(request, session, topic, errors={"propose": message}, status_code=503)
    session.commit()
    return RedirectResponse(f"/topics/{topic.id}/drivers", status_code=303)


def _driver_response(
    request: Request,
    driver: Driver,
    errors: dict[str, Message] | None = None,
    status_code: int = 200,
) -> Response:
    """Fragmento HTMX con el driver; sin HTMX, vuelve a la lista (o la muestra con errores)."""
    if request.headers.get("HX-Request") == "true" or errors:
        return render(
            request,
            "drivers/_driver.html",
            {"driver": driver, "driver_errors": errors or {}},
            status_code=status_code,
        )
    return RedirectResponse(
        f"/topics/{driver.topic_id}/drivers#driver-{driver.id}", status_code=303
    )


@router.post("/drivers/{driver_id}")
async def edit_driver(request: Request, driver_id: int, session: SessionDep) -> Response:
    driver = _get_driver(session, driver_id)
    form = await request.form()
    try:
        DriverService(session).edit(driver, DriverEdit(**{f: _text(form, f) for f in EDIT_FIELDS}))
    except InvalidDriver as exc:
        return _driver_response(request, driver, exc.errors, 422)
    session.commit()
    return _driver_response(request, driver)


@router.post("/drivers/{driver_id}/validate")
def validate_driver(request: Request, driver_id: int, session: SessionDep) -> Response:
    driver = _get_driver(session, driver_id)
    DriverService(session).validate(driver)
    session.commit()
    return _driver_response(request, driver)


@router.post("/drivers/{driver_id}/reject")
def reject_driver(request: Request, driver_id: int, session: SessionDep) -> Response:
    driver = _get_driver(session, driver_id)
    try:
        DriverService(session).reject(driver)
    except InvalidDriver as exc:
        return _driver_response(request, driver, exc.errors, 422)
    session.commit()
    return _driver_response(request, driver)


@router.post("/topics/{topic_id}/scenario-sets")
async def new_scenario_set(request: Request, topic_id: int, session: SessionDep) -> Response:
    topic = _get_topic(session, topic_id)
    form = await request.form()
    values = {f: _text(form, f) for f in SET_FIELDS}
    try:
        scenario_set = create_scenario_set(session, topic, ScenarioSetInput(**values))
    except InvalidScenarioSet as exc:
        return _drivers_page(
            request, session, topic, errors=exc.errors, set_values=values, status_code=422
        )
    session.commit()
    return RedirectResponse(f"/scenario-sets/{scenario_set.id}", status_code=303)


@router.get("/scenario-sets/{set_id}", response_class=HTMLResponse)
def show_scenario_set(request: Request, set_id: int, session: SessionDep) -> HTMLResponse:
    scenario_set = session.get(ScenarioSet, set_id)
    if scenario_set is None:
        raise HTTPException(status_code=404)
    context: dict[str, Any] = {
        "scenario_set": scenario_set,
        "topic": _get_topic(session, scenario_set.topic_id),
    }
    return render(request, "drivers/scenario_set.html", context)
