"""Esquemas de las salidas estructuradas del modelo (contracts/llm-outputs.md).

Base común: los esquemas de cada propósito se añaden con su historia de usuario.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StructuredOutput(BaseModel):
    """Base de toda salida del modelo: sin campos extra, para que el esquema sea estricto."""

    model_config = ConfigDict(extra="forbid")


# --- Historia 2 (contracts/llm-outputs.md §1 y §2) -----------------------------------------

SteepCode = Literal["S", "T", "E", "En", "P", "L", "Sec"]
SEGMENT_ID = r"^D\d+\.S\d+$"


class SignalProposal(StructuredOutput):
    """Redacción de una señal candidata elegida por el ranking (§1).

    El título y la justificación citan frases de los documentos de la señal (principio I).
    """

    title: str = Field(min_length=1, max_length=200)
    title_segment_ids: list[Annotated[str, Field(pattern=SEGMENT_ID)]] = Field(
        min_length=1, max_length=3
    )
    summary: str = Field(min_length=1, max_length=1000)
    justification: str = Field(min_length=1)
    justification_segment_ids: list[Annotated[str, Field(pattern=SEGMENT_ID)]] = Field(
        min_length=1, max_length=5
    )
    steep_primary: SteepCode
    steep_secondary: list[SteepCode] = Field(max_length=3)
    steep_tie: bool
    credibility: int = Field(ge=1, le=6)
    credibility_justification: str = Field(min_length=1)


class PairAssessment(StructuredOutput):
    """Comparación de un par candidato que las reglas no resuelven (§2)."""

    same_fact: bool
    same_fact_segment_ids: list[Annotated[str, Field(pattern=SEGMENT_ID)]] = Field(
        min_length=1, max_length=4
    )
    origin: Literal["same", "independent", "unknown"]
    origin_segment_ids: list[Annotated[str, Field(pattern=SEGMENT_ID)]] = Field(max_length=4)

    @model_validator(mode="after")
    def _same_origin_needs_evidence(self) -> PairAssessment:
        if self.origin == "same" and not self.origin_segment_ids:
            raise ValueError("origin = same requiere al menos una frase en origin_segment_ids")
        return self


# --- Historia 3 (contracts/llm-outputs.md §3) ----------------------------------------------


class DriverProposal(StructuredOutput):
    """Fuerza de cambio propuesta a partir de las señales aceptadas (FR-018)."""

    name: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1)
    impact: int = Field(ge=1, le=5)
    impact_justification: str = Field(min_length=1)
    uncertainty: int = Field(ge=1, le=5)
    uncertainty_justification: str = Field(min_length=1)
    supporting_signal_ids: list[int] = Field(min_length=1)


class DriverProposalList(StructuredOutput):
    drivers: list[DriverProposal] = Field(min_length=1, max_length=12)


# --- Historia 4 (contracts/llm-outputs.md §4) ----------------------------------------------

Confidence = Literal["low", "medium", "high"]


class AssumptionProposal(StructuredOutput):
    text: str = Field(min_length=1)
    confidence: Confidence


class SignpostProposal(StructuredOutput):
    """Indicador de alerta temprana: qué se observa, umbral y dónde se sigue (FR-024)."""

    observable: str = Field(min_length=1)
    threshold: str = Field(min_length=1)
    tracking_source: str = Field(min_length=1)


class ScenarioProposal(StructuredOutput):
    """Un escenario para una combinación de polos. Sin plausibilidad: la asigna el analista."""

    pole_a: Literal[1, 2]
    pole_b: Literal[1, 2]
    name: str = Field(min_length=1, max_length=200)
    narrative: str = Field(min_length=1)
    logic: str = Field(min_length=1)
    implications: str = Field(min_length=1)
    assumptions: list[AssumptionProposal] = Field(min_length=1)
    signposts: list[SignpostProposal] = Field(min_length=1)
    supporting_signal_ids: list[int]


class ScenarioSetProposal(StructuredOutput):
    scenarios: list[ScenarioProposal] = Field(min_length=4, max_length=4)

    @model_validator(mode="after")
    def _four_combinations(self) -> ScenarioSetProposal:
        combos = {(s.pole_a, s.pole_b) for s in self.scenarios}
        if combos != {(1, 1), (1, 2), (2, 1), (2, 2)}:
            raise ValueError("las cuatro combinaciones de polos deben aparecer una vez cada una")
        return self


# --- Historia 5 (contracts/llm-outputs.md §5) ----------------------------------------------

Section = Literal[
    "summary",
    "current_situation",
    "key_signals",
    "drivers",
    "scenarios",
    "implications",
    "signposts",
    "methodology",
]


class EvidenceRef(StructuredOutput):
    """Frases citadas (1–3, contiguas, del mismo documento). Nunca texto de cita.

    Sin restricciones de forma en el esquema: un identificador mal formado o un número de frases
    fuera de rango no invalida toda la respuesta, sino que lo marca el verificador en esa
    afirmación y el analista lo ve (contracts/llm-outputs.md §5)."""

    segment_ids: list[str]


class ClaimDraft(StructuredOutput):
    section: Section
    text: str = Field(min_length=1)
    kind: Literal["fact", "trend", "judgment"]
    # Obligatoria en los juicios: si falta, lo marca el verificador (regla 1).
    confidence: Confidence | None
    evidence: list[EvidenceRef]


class ReportDraft(StructuredOutput):
    claims: list[ClaimDraft] = Field(min_length=1)


# --- Traducción de un conjunto validado (T087; contracts/llm-outputs.md §6) ----------------


class SignpostTranslation(StructuredOutput):
    observable: str = Field(min_length=1)
    threshold: str = Field(min_length=1)
    tracking_source: str = Field(min_length=1)


class ScenarioTranslation(StructuredOutput):
    """Un escenario traducido. Sin plausibilidad ni confianzas: se copian del original.

    Supuestos e indicadores van en el mismo orden y en el mismo número que en el original; el
    sistema lo comprueba al guardar."""

    pole_a: Literal[1, 2]
    pole_b: Literal[1, 2]
    name: str = Field(min_length=1, max_length=200)
    narrative: str = Field(min_length=1)
    logic: str = Field(min_length=1)
    implications: str
    plausibility_justification: str = Field(min_length=1)
    assumptions: list[str] = Field(min_length=1)
    signposts: list[SignpostTranslation] = Field(min_length=1)


class ScenarioSetTranslation(StructuredOutput):
    focal_question: str = Field(min_length=1)
    axis_a_name: str = Field(min_length=1, max_length=200)
    axis_b_name: str = Field(min_length=1, max_length=200)
    axis_a_pole_1: str = Field(min_length=1)
    axis_a_pole_2: str = Field(min_length=1)
    axis_b_pole_1: str = Field(min_length=1)
    axis_b_pole_2: str = Field(min_length=1)
    scenarios: list[ScenarioTranslation] = Field(min_length=4, max_length=4)

    @model_validator(mode="after")
    def _four_combinations(self) -> ScenarioSetTranslation:
        combos = {(s.pole_a, s.pole_b) for s in self.scenarios}
        if combos != {(1, 1), (1, 2), (2, 1), (2, 2)}:
            raise ValueError("las cuatro combinaciones de polos deben aparecer una vez cada una")
        return self
