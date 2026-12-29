"""Drivers: propuesta a partir de las señales aceptadas, edición, validación y rechazo (T067;
FR-018, FR-019; contracts/llm-outputs.md §3).

Todo se valida antes de cambiar nada: un error no deja drivers a medias. La llamada al modelo
queda en `model_calls` aunque falle; la confirma quien llama.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from atalaya.config import Purpose
from atalaya.db.models import (
    AuthoredBy,
    Driver,
    DriverStatus,
    ModelCall,
    ModelCallOutcome,
    ScenarioSet,
    Signal,
    SignalStatus,
    Topic,
)
from atalaya.i18n import N_, Message
from atalaya.llm.prompts import propose_drivers
from atalaya.llm.router import ModelRouter, ModelUnavailableError
from atalaya.llm.schemas import DriverProposalList


class InvalidDriver(ValueError):
    """Datos del analista no válidos; `errors` va por campo."""

    def __init__(self, errors: dict[str, Message]) -> None:
        super().__init__("; ".join(e.msgid for e in errors.values()))
        self.errors = errors


@dataclass(frozen=True)
class DriverEdit:
    name: str
    description: str
    impact: str
    impact_justification: str
    uncertainty: str
    uncertainty_justification: str


def accepted_signals(session: Session, topic: Topic) -> list[Signal]:
    """Señales aceptadas del tema (las pendientes de revisión siguen aceptadas)."""
    return list(
        session.scalars(
            select(Signal)
            .where(Signal.topic_id == topic.id, Signal.status == SignalStatus.ACCEPTED)
            .order_by(Signal.id)
        )
    )


def _score(raw: str) -> int | None:
    value = raw.strip()
    if value.isdigit() and 1 <= int(value) <= 5:
        return int(value)
    return None


class DriverService:
    def __init__(self, session: Session) -> None:
        self._session = session

    def propose(self, topic: Topic, router: ModelRouter) -> list[Driver]:
        """Pide drivers al modelo. `InvalidDriver` sin señales aceptadas (no se llama al
        modelo); `ModelUnavailableError` si falla el modelo o cita señales que no se enviaron."""
        signals = accepted_signals(self._session, topic)
        if not signals:
            raise InvalidDriver(
                {
                    "signals": Message(
                        N_("No hay señales aceptadas en este tema: acepta alguna primero.")
                    )
                }
            )
        shown = propose_drivers.shown_signals(signals)
        result = router.structured(
            Purpose.DRIVERS,
            system=propose_drivers.SYSTEM,
            user=propose_drivers.build_user(topic, signals),
            schema=DriverProposalList,
            related_type="topic",
            related_id=topic.id,
        )
        by_id = {s.id: s for s in shown}
        cited = {i for d in result.parsed.drivers for i in d.supporting_signal_ids}
        unknown = sorted(cited - by_id.keys())
        if unknown:
            call = self._session.get(ModelCall, result.model_call_id)
            message = (
                "invalid_reference: la respuesta cita señales que no se enviaron "
                f"({', '.join(str(i) for i in unknown)})"
            )
            if call is not None:
                call.outcome = ModelCallOutcome.ERROR
                call.error = message
                self._session.flush()
            raise ModelUnavailableError(message)

        drivers = []
        for proposal in result.parsed.drivers:
            driver = Driver(
                topic_id=topic.id,
                name=proposal.name.strip(),
                description=proposal.description.strip(),
                impact=proposal.impact,
                impact_justification=proposal.impact_justification.strip(),
                uncertainty=proposal.uncertainty,
                uncertainty_justification=proposal.uncertainty_justification.strip(),
                status=DriverStatus.PROPOSED,
                authored_by=AuthoredBy.SYSTEM,
                model_call_id=result.model_call_id,
            )
            driver.signals = [by_id[i] for i in dict.fromkeys(proposal.supporting_signal_ids)]
            self._session.add(driver)
            drivers.append(driver)
        self._session.flush()
        return drivers

    def edit(self, driver: Driver, data: DriverEdit) -> None:
        errors: dict[str, Message] = {}
        impact, uncertainty = _score(data.impact), _score(data.uncertainty)
        if not data.name.strip():
            errors["name"] = Message(N_("El nombre es obligatorio."))
        if not data.description.strip():
            errors["description"] = Message(N_("La descripción es obligatoria."))
        if impact is None:
            errors["impact"] = Message(N_("El impacto va de 1 a 5."))
        if not data.impact_justification.strip():
            errors["impact_justification"] = Message(
                N_("La justificación del impacto es obligatoria.")
            )
        if uncertainty is None:
            errors["uncertainty"] = Message(N_("La incertidumbre va de 1 a 5."))
        if not data.uncertainty_justification.strip():
            errors["uncertainty_justification"] = Message(
                N_("La justificación de la incertidumbre es obligatoria.")
            )
        if errors or impact is None or uncertainty is None:
            raise InvalidDriver(errors)
        driver.name = data.name.strip()
        driver.description = data.description.strip()
        driver.impact = impact
        driver.impact_justification = data.impact_justification.strip()
        driver.uncertainty = uncertainty
        driver.uncertainty_justification = data.uncertainty_justification.strip()
        self._session.flush()

    def validate(self, driver: Driver) -> None:
        driver.status = DriverStatus.VALIDATED
        self._session.flush()

    def reject(self, driver: Driver) -> None:
        in_use = self._session.scalar(
            select(ScenarioSet.id).where(
                (ScenarioSet.axis_a_driver_id == driver.id)
                | (ScenarioSet.axis_b_driver_id == driver.id)
            )
        )
        if in_use is not None:
            raise InvalidDriver(
                {"status": Message(N_("Este driver es un eje de un conjunto de escenarios."))}
            )
        driver.status = DriverStatus.REJECTED
        self._session.flush()
