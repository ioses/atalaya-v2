"""Conjuntos de escenarios 2×2: ejes, polos y aviso de correlación (T068; FR-019–FR-021), y
sus cuatro escenarios: generación, edición, supuestos, indicadores y validación (T073;
FR-022–FR-025, data-model.md §4, contracts/llm-outputs.md §4).

Todo se valida antes de cambiar nada. La llamada al modelo queda en `model_calls` aunque falle;
la confirma quien llama.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from atalaya.analysis.drivers import accepted_signals
from atalaya.config import Purpose
from atalaya.db.models import (
    Driver,
    DriverStatus,
    Level,
    ModelCall,
    ModelCallOutcome,
    Scenario,
    ScenarioAssumption,
    ScenarioSet,
    ScenarioSetStatus,
    ScenarioSignpost,
    ScenarioStatus,
    Topic,
)
from atalaya.i18n import N_, Message
from atalaya.llm.prompts import propose_scenarios
from atalaya.llm.prompts.propose_drivers import shown_signals
from atalaya.llm.router import ModelRouter, ModelUnavailableError
from atalaya.llm.schemas import ScenarioSetProposal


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


@dataclass(frozen=True)
class ScenarioSetEdit:
    focal_question: str
    axis_a_pole_1: str
    axis_a_pole_2: str
    axis_b_pole_1: str
    axis_b_pole_2: str
    # Solo en una traducción: nombres de los ejes en su idioma (T087).
    axis_a_label: str = ""
    axis_b_label: str = ""


LABEL_ERRORS = {
    "axis_a_label": N_("Falta el nombre del eje A."),
    "axis_b_label": N_("Falta el nombre del eje B."),
}


def edit_scenario_set(session: Session, scenario_set: ScenarioSet, data: ScenarioSetEdit) -> None:
    """Corrige la pregunta focal y los polos de un conjunto en borrador (y, en una traducción,
    los nombres de los ejes); los escenarios ya generados se mantienen (FR-020, FR-023)."""
    if scenario_set.status == ScenarioSetStatus.VALIDATED:
        raise InvalidScenarioSet(
            {"set": Message(N_("El conjunto ya está validado: no se puede modificar."))}
        )
    errors: dict[str, Message] = {}
    if not data.focal_question.strip():
        errors["focal_question"] = Message(N_("La pregunta focal es obligatoria."))
    poles = {field: getattr(data, field).strip() for field in POLE_ERRORS}
    for field, message in POLE_ERRORS.items():
        if not poles[field]:
            errors[field] = Message(message)
    labels = {field: getattr(data, field).strip() for field in LABEL_ERRORS}
    if scenario_set.translation_of_id is not None:
        for field, message in LABEL_ERRORS.items():
            if not labels[field]:
                errors[field] = Message(message)
    if errors:
        raise InvalidScenarioSet(errors)
    scenario_set.focal_question = data.focal_question.strip()
    for field, value in poles.items():
        setattr(scenario_set, field, value)
    if scenario_set.translation_of_id is not None:
        for field, value in labels.items():
            setattr(scenario_set, field, value)
    session.flush()


# --- Escenarios (Historia 4) ----------------------------------------------------------------

LEVELS = {level.value for level in Level}


@dataclass(frozen=True)
class ScenarioEdit:
    name: str
    narrative: str
    logic: str
    implications: str
    plausibility: str
    plausibility_justification: str


def _editable(scenario_set: ScenarioSet) -> None:
    if scenario_set.status == ScenarioSetStatus.VALIDATED:
        raise InvalidScenarioSet(
            {"set": Message(N_("El conjunto ya está validado: no se puede modificar."))}
        )


def _original_of(scenario: Scenario) -> Scenario | None:
    """En una traducción, el escenario del original con los mismos polos."""
    source = scenario.scenario_set.translation_of
    if source is None:
        return None
    return next(
        (
            sc
            for sc in source.scenarios
            if (sc.pole_a, sc.pole_b) == (scenario.pole_a, scenario.pole_b)
        ),
        None,
    )


class ScenarioService:
    def __init__(self, session: Session) -> None:
        self._session = session

    def generate(self, scenario_set: ScenarioSet, router: ModelRouter) -> list[Scenario]:
        """Pide al modelo los cuatro escenarios, sin plausibilidad (FR-022, FR-025).

        `InvalidScenarioSet` si el conjunto ya tiene escenarios o está validado (no se llama al
        modelo); `ModelUnavailableError` si falla el modelo, si devuelve combinaciones repetidas
        o si cita señales que no se enviaron. En ningún caso se guarda un escenario a medias."""
        _editable(scenario_set)
        if scenario_set.scenarios:
            raise InvalidScenarioSet(
                {"generate": Message(N_("Este conjunto ya tiene sus cuatro escenarios."))}
            )
        topic = self._session.get(Topic, scenario_set.topic_id)
        if topic is None:  # imposible por la clave foránea; se comprueba para el tipo
            raise ValueError(f"conjunto {scenario_set.id} sin tema")
        signals = accepted_signals(self._session, topic)
        axes = {scenario_set.axis_a_driver_id, scenario_set.axis_b_driver_id}
        others = [
            d
            for d in self._session.scalars(
                select(Driver)
                .where(Driver.topic_id == topic.id, Driver.status == DriverStatus.VALIDATED)
                .order_by(Driver.id)
            )
            if d.id not in axes
        ]
        result = router.structured(
            Purpose.SCENARIOS,
            system=propose_scenarios.SYSTEM,
            user=propose_scenarios.build_user(topic, scenario_set, others, signals),
            schema=ScenarioSetProposal,
            related_type="scenario_set",
            related_id=scenario_set.id,
        )
        by_id = {s.id: s for s in shown_signals(signals)}
        cited = {i for p in result.parsed.scenarios for i in p.supporting_signal_ids}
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

        scenarios = []
        for p in sorted(result.parsed.scenarios, key=lambda p: (p.pole_a, p.pole_b)):
            scenario = Scenario(
                pole_a=p.pole_a,
                pole_b=p.pole_b,
                name=p.name.strip(),
                narrative=p.narrative.strip(),
                logic=p.logic.strip(),
                implications=p.implications.strip(),
                plausibility=None,
                plausibility_justification=None,
                status=ScenarioStatus.DRAFT,
            )
            scenario.assumptions = [
                ScenarioAssumption(text=a.text.strip(), confidence=Level(a.confidence))
                for a in p.assumptions
            ]
            scenario.signposts = [
                ScenarioSignpost(
                    observable=g.observable.strip(),
                    threshold=g.threshold.strip(),
                    tracking_source=g.tracking_source.strip(),
                    is_key=i == 0,  # por defecto, el primero de cada escenario
                )
                for i, g in enumerate(p.signposts)
            ]
            scenario.signals = [by_id[i] for i in sorted(set(p.supporting_signal_ids))]
            scenarios.append(scenario)
        scenario_set.scenarios = scenarios
        scenario_set.model_call_id = result.model_call_id
        self._session.flush()
        return scenarios

    def edit(self, scenario: Scenario, data: ScenarioEdit) -> None:
        """Edita textos y plausibilidad; la plausibilidad exige justificación (FR-025)."""
        _editable(scenario.scenario_set)
        errors: dict[str, Message] = {}
        for field, message in (
            ("name", N_("El nombre es obligatorio.")),
            ("narrative", N_("La narrativa es obligatoria.")),
            ("logic", N_("La lógica es obligatoria.")),
        ):
            if not getattr(data, field).strip():
                errors[field] = Message(message)
        plausibility = data.plausibility.strip()
        justification = data.plausibility_justification.strip()
        if plausibility and plausibility not in LEVELS:
            errors["plausibility"] = Message(N_("Elige una plausibilidad: baja, media o alta."))
        elif plausibility and not justification:
            errors["plausibility_justification"] = Message(
                N_("La plausibilidad necesita una justificación.")
            )
        elif (original := _original_of(scenario)) is not None and (
            (original.plausibility.value if original.plausibility else "") != plausibility
        ):
            errors["plausibility"] = Message(
                N_(
                    "La plausibilidad se decide en el conjunto original: la traducción "
                    "mantiene la misma."
                )
            )
        if errors:
            raise InvalidScenarioSet(errors)
        scenario.name = data.name.strip()
        scenario.narrative = data.narrative.strip()
        scenario.logic = data.logic.strip()
        scenario.implications = data.implications.strip()
        scenario.plausibility = Level(plausibility) if plausibility else None
        scenario.plausibility_justification = justification if plausibility else None
        self._session.flush()

    def add_assumption(self, scenario: Scenario, text: str, confidence: str) -> None:
        _editable(scenario.scenario_set)
        errors: dict[str, Message] = {}
        if not text.strip():
            errors["assumption_text"] = Message(N_("El supuesto necesita un texto."))
        if confidence.strip() not in LEVELS:
            errors["assumption_confidence"] = Message(
                N_("Elige la confianza del supuesto: baja, media o alta.")
            )
        if errors:
            raise InvalidScenarioSet(errors)
        scenario.assumptions.append(
            ScenarioAssumption(text=text.strip(), confidence=Level(confidence.strip()))
        )
        self._session.flush()

    def delete_assumption(self, assumption: ScenarioAssumption) -> None:
        scenario = assumption.scenario
        _editable(scenario.scenario_set)
        if len(scenario.assumptions) <= 1:
            raise InvalidScenarioSet(
                {"assumption": Message(N_("Un escenario necesita al menos un supuesto."))}
            )
        scenario.assumptions.remove(assumption)
        self._session.flush()

    def add_signpost(
        self, scenario: Scenario, observable: str, threshold: str, tracking_source: str
    ) -> None:
        _editable(scenario.scenario_set)
        errors: dict[str, Message] = {}
        for field, value, message in (
            ("signpost_observable", observable, N_("Indica qué se observa.")),
            ("signpost_threshold", threshold, N_("Indica el umbral.")),
            ("signpost_tracking_source", tracking_source, N_("Indica dónde se sigue.")),
        ):
            if not value.strip():
                errors[field] = Message(message)
        if errors:
            raise InvalidScenarioSet(errors)
        scenario.signposts.append(
            ScenarioSignpost(
                observable=observable.strip(),
                threshold=threshold.strip(),
                tracking_source=tracking_source.strip(),
            )
        )
        self._session.flush()

    def set_key(self, signpost: ScenarioSignpost, key: bool) -> None:
        """Marca o desmarca un indicador como clave (va al cuerpo del informe; FR-026)."""
        _editable(signpost.scenario.scenario_set)
        signpost.is_key = key
        self._session.flush()

    def delete_signpost(self, signpost: ScenarioSignpost) -> None:
        scenario = signpost.scenario
        _editable(scenario.scenario_set)
        if len(scenario.signposts) <= 1:
            raise InvalidScenarioSet(
                {"signpost": Message(N_("Un escenario necesita al menos un indicador."))}
            )
        scenario.signposts.remove(signpost)
        self._session.flush()

    def validate(self, scenario_set: ScenarioSet) -> None:
        """Valida el conjunto si los cuatro escenarios cumplen FR-023 y FR-025; si no, dice qué
        le falta a cada uno y no cambia nada."""
        _editable(scenario_set)
        errors: dict[str, Message] = {}
        if not scenario_set.focal_question.strip():
            errors["focal_question"] = Message(N_("La pregunta focal es obligatoria."))
        if len(scenario_set.scenarios) != 4:
            errors["generate"] = Message(N_("Genera primero los cuatro escenarios."))
        for sc in scenario_set.scenarios:
            missing = [
                (not sc.name.strip() or not sc.narrative.strip() or not sc.logic.strip(), "text"),
                (not sc.assumptions, "assumptions"),
                (not sc.signposts, "signposts"),
                (sc.plausibility is None, "plausibility"),
            ]
            for is_missing, what in missing:
                if is_missing:
                    errors[f"scenario_{sc.id}_{what}"] = Message(
                        MISSING[what], {"name": sc.name or f"{sc.pole_a}/{sc.pole_b}"}
                    )
        if errors:
            raise InvalidScenarioSet(errors)
        for sc in scenario_set.scenarios:
            sc.status = ScenarioStatus.VALIDATED
        scenario_set.status = ScenarioSetStatus.VALIDATED
        self._session.flush()


MISSING = {
    "text": N_("«%(name)s»: faltan el nombre, la narrativa o la lógica."),
    "assumptions": N_("«%(name)s»: falta al menos un supuesto."),
    "signposts": N_("«%(name)s»: falta al menos un indicador de alerta temprana."),
    "plausibility": N_("«%(name)s»: falta la plausibilidad con su justificación."),
}
