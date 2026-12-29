"""Conjuntos de escenarios 2×2: ejes, polos y aviso de correlación (T068; FR-019–FR-021,
data-model.md §4). La generación de los cuatro escenarios llega con la Historia 4.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from atalaya.db.models import Driver, DriverStatus, ScenarioSet, ScenarioSetStatus, Topic
from atalaya.i18n import N_, Message


class InvalidScenarioSet(ValueError):
    def __init__(self, errors: dict[str, Message]) -> None:
        super().__init__("; ".join(e.msgid for e in errors.values()))
        self.errors = errors


@dataclass(frozen=True)
class ScenarioSetInput:
    focal_question: str
    horizon_year: str
    axis_a_driver_id: str
    axis_b_driver_id: str
    axis_a_pole_1: str
    axis_a_pole_2: str
    axis_b_pole_1: str
    axis_b_pole_2: str


POLE_ERRORS = {
    "axis_a_pole_1": N_("Falta el primer polo del eje A."),
    "axis_a_pole_2": N_("Falta el segundo polo del eje A."),
    "axis_b_pole_1": N_("Falta el primer polo del eje B."),
    "axis_b_pole_2": N_("Falta el segundo polo del eje B."),
}


def correlated(a: set[int], b: set[int]) -> bool:
    """FR-021: aviso si las señales compartidas son más de la mitad de las de cualquiera."""
    shared = len(a & b)
    return shared * 2 > len(a) or shared * 2 > len(b)


def create_scenario_set(session: Session, topic: Topic, data: ScenarioSetInput) -> ScenarioSet:
    errors: dict[str, Message] = {}
    if not data.focal_question.strip():
        errors["focal_question"] = Message(N_("La pregunta focal es obligatoria."))
    horizon = data.horizon_year.strip()
    if not (horizon.isdigit() and len(horizon) == 4):
        errors["horizon_year"] = Message(N_("El horizonte es un año de cuatro cifras."))

    def axis(raw: str, field: str, message: str) -> Driver | None:
        driver = session.get(Driver, int(raw)) if raw.strip().isdigit() else None
        if driver is None or driver.topic_id != topic.id or driver.status != DriverStatus.VALIDATED:
            errors[field] = Message(message)
            return None
        return driver

    a = axis(
        data.axis_a_driver_id,
        "axis_a_driver_id",
        N_("El eje A debe ser un driver validado de este tema."),
    )
    b = axis(
        data.axis_b_driver_id,
        "axis_b_driver_id",
        N_("El eje B debe ser un driver validado de este tema."),
    )
    if a is not None and b is not None and a.id == b.id:
        errors["axis_b_driver_id"] = Message(N_("Elige dos drivers distintos."))
    poles = {field: getattr(data, field).strip() for field in POLE_ERRORS}
    for field, message in POLE_ERRORS.items():
        if not poles[field]:
            errors[field] = Message(message)
    if errors or a is None or b is None:
        raise InvalidScenarioSet(errors)

    scenario_set = ScenarioSet(
        topic_id=topic.id,
        focal_question=data.focal_question.strip(),
        horizon_year=int(horizon),
        axis_a_driver_id=a.id,
        axis_b_driver_id=b.id,
        correlation_warning=correlated({s.id for s in a.signals}, {s.id for s in b.signals}),
        status=ScenarioSetStatus.DRAFT,
        **poles,
    )
    session.add(scenario_set)
    session.flush()
    return scenario_set
