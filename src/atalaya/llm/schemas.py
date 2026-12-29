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
