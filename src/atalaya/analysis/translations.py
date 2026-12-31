"""Traducción de un conjunto de escenarios validado a otro idioma (T087; FR-026a;
contracts/llm-outputs.md §6).

El modelo traduce los textos; el sistema crea un conjunto nuevo en borrador con los mismos ejes,
polos, señales de apoyo, plausibilidades, confianzas e indicadores clave que el original. El
analista lo revisa y lo valida con las rutas de cualquier conjunto. Un informe en otro idioma
usa solo una traducción validada (`set_for_language`).

Todo se comprueba antes de llamar al modelo; si la respuesta no corresponde al original (otro
número de supuestos o indicadores), la llamada queda como error y no se guarda nada.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from atalaya.analysis.scenarios import InvalidScenarioSet
from atalaya.config import Purpose
from atalaya.db.models import (
    ModelCall,
    ModelCallOutcome,
    Scenario,
    ScenarioAssumption,
    ScenarioSet,
    ScenarioSetStatus,
    ScenarioSignpost,
    ScenarioStatus,
)
from atalaya.i18n import N_, Message
from atalaya.llm.prompts import translate_scenarios
from atalaya.llm.router import ModelRouter, ModelUnavailableError
from atalaya.llm.schemas import ScenarioSetTranslation, ScenarioTranslation

LANGUAGES = ("es", "en")


def existing_translation(
    session: Session, source: ScenarioSet, language: str
) -> ScenarioSet | None:
    return session.scalar(
        select(ScenarioSet).where(
            ScenarioSet.translation_of_id == source.id, ScenarioSet.language == language
        )
    )


def _check_request(session: Session, source: ScenarioSet, language: str) -> None:
    error: str | None = None
    if language not in LANGUAGES:
        error = N_("Elige el idioma de la traducción: español o inglés.")
    elif source.translation_of_id is not None:
        error = N_("Una traducción no se vuelve a traducir: traduce el conjunto original.")
    elif source.status != ScenarioSetStatus.VALIDATED:
        error = N_("Solo se traduce un conjunto validado.")
    elif source.language == language:
        error = N_("El conjunto ya está en ese idioma.")
    elif existing_translation(session, source, language) is not None:
        error = N_("Este conjunto ya tiene una traducción a ese idioma.")
    if error:
        raise InvalidScenarioSet({"translate": Message(error)})


def _mismatch(source: ScenarioSet, parsed: ScenarioSetTranslation) -> str | None:
    by_poles: dict[tuple[int, int], ScenarioTranslation] = {
        (p.pole_a, p.pole_b): p for p in parsed.scenarios
    }
    for sc in source.scenarios:
        p = by_poles[(sc.pole_a, sc.pole_b)]
        if len(p.assumptions) != len(sc.assumptions):
            return (
                f"escenario {sc.pole_a}{sc.pole_b}: {len(p.assumptions)} supuestos traducidos "
                f"para {len(sc.assumptions)}"
            )
        if len(p.signposts) != len(sc.signposts):
            return (
                f"escenario {sc.pole_a}{sc.pole_b}: {len(p.signposts)} indicadores traducidos "
                f"para {len(sc.signposts)}"
            )
    return None


def _scenario(source: Scenario, p: ScenarioTranslation) -> Scenario:
    scenario = Scenario(
        pole_a=source.pole_a,
        pole_b=source.pole_b,
        name=p.name.strip(),
        narrative=p.narrative.strip(),
        logic=p.logic.strip(),
        implications=p.implications.strip(),
        # La plausibilidad y las confianzas son decisiones del analista en el original.
        plausibility=source.plausibility,
        plausibility_justification=p.plausibility_justification.strip(),
        status=ScenarioStatus.DRAFT,
    )
    scenario.assumptions = [
        ScenarioAssumption(text=text.strip(), confidence=a.confidence)
        for a, text in zip(source.assumptions, p.assumptions, strict=True)
    ]
    scenario.signposts = [
        ScenarioSignpost(
            observable=g.observable.strip(),
            threshold=g.threshold.strip(),
            tracking_source=g.tracking_source.strip(),
            is_key=source_g.is_key,
        )
        for source_g, g in zip(source.signposts, p.signposts, strict=True)
    ]
    scenario.signals = list(source.signals)
    return scenario


def translate_set(
    session: Session, source: ScenarioSet, language: str, router: ModelRouter
) -> ScenarioSet:
    """Crea la traducción en borrador. `InvalidScenarioSet` (sin llamada al modelo) o
    `ModelUnavailableError` (llamada registrada, nada guardado)."""
    _check_request(session, source, language)
    result = router.structured(
        Purpose.TRANSLATE,
        system=translate_scenarios.system_prompt(source.language, language),
        user=translate_scenarios.build_user(source),
        schema=ScenarioSetTranslation,
        related_type="scenario_set",
        related_id=source.id,
    )
    parsed = result.parsed
    mismatch = _mismatch(source, parsed)
    if mismatch:
        message = f"invalid_structure: la traducción no corresponde al original ({mismatch})"
        call = session.get(ModelCall, result.model_call_id)
        if call is not None:
            call.outcome = ModelCallOutcome.ERROR
            call.error = message
            session.flush()
        raise ModelUnavailableError(message)

    by_poles: dict[tuple[int, int], ScenarioTranslation] = {
        (p.pole_a, p.pole_b): p for p in parsed.scenarios
    }
    translation = ScenarioSet(
        topic_id=source.topic_id,
        language=language,
        translation_of_id=source.id,
        focal_question=parsed.focal_question.strip(),
        horizon_year=source.horizon_year,
        axis_a_driver_id=source.axis_a_driver_id,
        axis_b_driver_id=source.axis_b_driver_id,
        axis_a_label=parsed.axis_a_name.strip(),
        axis_b_label=parsed.axis_b_name.strip(),
        axis_a_pole_1=parsed.axis_a_pole_1.strip(),
        axis_a_pole_2=parsed.axis_a_pole_2.strip(),
        axis_b_pole_1=parsed.axis_b_pole_1.strip(),
        axis_b_pole_2=parsed.axis_b_pole_2.strip(),
        correlation_warning=source.correlation_warning,
        status=ScenarioSetStatus.DRAFT,
        model_call_id=result.model_call_id,
    )
    translation.scenarios = [
        _scenario(sc, by_poles[(sc.pole_a, sc.pole_b)]) for sc in source.scenarios
    ]
    session.add(translation)
    session.flush()
    return translation


# Un mensaje por idioma: los parámetros de un mensaje no se traducen.
MISSING_TRANSLATION = {
    "es": N_(
        "Un informe en español necesita una traducción validada del conjunto «%(set)s». "
        "Tradúcelo desde la página del conjunto, revisa la traducción y valídala."
    ),
    "en": N_(
        "Un informe en inglés necesita una traducción validada del conjunto «%(set)s». "
        "Tradúcelo desde la página del conjunto, revisa la traducción y valídala."
    ),
}
DRAFT_TRANSLATION = {
    "es": N_(
        "La traducción al español de este conjunto está en borrador: revísala y valídala "
        "antes de generar el informe."
    ),
    "en": N_(
        "La traducción al inglés de este conjunto está en borrador: revísala y valídala "
        "antes de generar el informe."
    ),
}


def set_for_language(session: Session, chosen: ScenarioSet, language: str) -> ScenarioSet:
    """El conjunto que usa un informe en `language`: el original si está en ese idioma; si no,
    su traducción validada. Sin traducción validada, `InvalidScenarioSet` con un mensaje claro."""
    source = chosen.translation_of or chosen
    if source.language == language:
        return source
    translation = existing_translation(session, source, language)
    if translation is not None and translation.status == ScenarioSetStatus.VALIDATED:
        return translation
    message = (
        Message(MISSING_TRANSLATION[language], {"set": source.focal_question})
        if translation is None
        else Message(DRAFT_TRANSLATION[language])
    )
    raise InvalidScenarioSet({"scenario_set_id": message})
