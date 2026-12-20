"""`GET /model-calls`: registro de uso de modelos (T029, FR-038)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from atalaya.config import Purpose
from atalaya.db.models import ModelCall, ModelCallOutcome
from atalaya.db.session import get_session
from atalaya.web.templating import gettext_for, render

router = APIRouter()

PAGE_SIZE = 200


@router.get("/model-calls", response_class=HTMLResponse)
def list_model_calls(
    request: Request, session: Annotated[Session, Depends(get_session)]
) -> HTMLResponse:
    calls = session.scalars(
        select(ModelCall)
        .order_by(ModelCall.created_at.desc(), ModelCall.id.desc())
        .limit(PAGE_SIZE)
    ).all()
    _ = gettext_for(request)
    purpose_labels = {
        Purpose.SIGNALS: _("Señales"),
        Purpose.DRIVERS: _("Drivers"),
        Purpose.SCENARIOS: _("Escenarios"),
        Purpose.REPORT: _("Informe"),
    }
    outcome_labels = {
        ModelCallOutcome.OK: _("Correcta"),
        ModelCallOutcome.ERROR: _("Error"),
        ModelCallOutcome.REFUSAL: _("Rechazada por el modelo"),
        ModelCallOutcome.MAX_TOKENS: _("Cortada por límite de tokens"),
    }
    return render(
        request,
        "model_calls.html",
        {"calls": calls, "purpose_labels": purpose_labels, "outcome_labels": outcome_labels},
    )
