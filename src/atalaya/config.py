"""Configuración de Atalaya (T012; research.md §8, §10 y §16).

Todo se lee de variables de entorno. Los umbrales de similitud no tienen valor por defecto:
salen de la calibración (`config/thresholds.toml`) y, si faltan, el sistema está "sin calibrar".
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"
CALIBRATION_DIR = Path(__file__).resolve().parents[2] / "calibration"

Effort = Literal["low", "medium", "high", "xhigh", "max"]


class Purpose(StrEnum):
    """Propósitos de llamada al modelo; cada uno tiene su modelo y su esfuerzo."""

    SIGNALS = "propose_signals"
    # Comparación de pares de documentos (research.md §8): usa el modelo de señales.
    COMPARE = "compare_documents"
    DRIVERS = "propose_drivers"
    SCENARIOS = "propose_scenarios"
    # Traducción de un conjunto validado a otro idioma, como borrador para el analista (T087).
    TRANSLATE = "translate_scenarios"
    REPORT = "generate_report"


@dataclass(frozen=True)
class ModelChoice:
    model: str
    effort: Effort
    # Límite de tokens de salida (incluido el razonamiento del modelo).
    max_tokens: int = 16000


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    database_url: str
    atalaya_port: int = 8000
    atalaya_in_container: bool = False
    # Recogida diaria en segundo plano (research.md §5); los tests la desactivan.
    atalaya_scheduler_enabled: bool = True

    anthropic_api_key: SecretStr | None = None
    atalaya_llm_provider: Literal["anthropic"] = "anthropic"
    atalaya_llm_model_signals: str = "claude-sonnet-5-5"
    atalaya_llm_model_drivers: str = "claude-opus-5-5"
    atalaya_llm_model_scenarios: str = "claude-opus-5-5"
    atalaya_llm_model_translate: str = "claude-sonnet-5-5"
    atalaya_llm_model_report: str = "claude-opus-5-5"
    atalaya_llm_effort_signals: Effort = "medium"
    atalaya_llm_effort_drivers: Effort = "medium"
    atalaya_llm_effort_scenarios: Effort = "medium"
    atalaya_llm_effort_translate: Effort = "medium"
    atalaya_llm_effort_report: Effort = "medium"
    # Límite de salida: el informe necesita más que los demás propósitos (16 000).
    atalaya_llm_max_tokens_report: int = Field(default=32000, ge=1024)
    atalaya_llm_max_tokens_translate: int = Field(default=16000, ge=1024)

    # Verificador (research.md §11 y §16).
    min_quote_chars: int = Field(default=20, ge=1)
    max_segments_per_citation: int = Field(default=3, ge=1)
    # Extensión objetivo del informe (FR-026): fuera de rango solo se avisa.
    report_min_words: int = 800
    report_max_words: int = 2000

    # Marcadores de agencia para detectar un origen común (research.md §8).
    agency_markers: list[str] = Field(
        default_factory=lambda: [
            "EFE",
            "Europa Press",
            "Reuters",
            "AFP",
            "AP",
            "ANSA",
            "dpa",
            "Xinhua",
            "Prensa Latina",
        ]
    )

    config_dir: Path = CONFIG_DIR
    calibration_dir: Path = CALIBRATION_DIR

    def model_for(self, purpose: Purpose) -> ModelChoice:
        match purpose:
            case Purpose.SIGNALS | Purpose.COMPARE:
                return ModelChoice(self.atalaya_llm_model_signals, self.atalaya_llm_effort_signals)
            case Purpose.DRIVERS:
                return ModelChoice(self.atalaya_llm_model_drivers, self.atalaya_llm_effort_drivers)
            case Purpose.SCENARIOS:
                return ModelChoice(
                    self.atalaya_llm_model_scenarios, self.atalaya_llm_effort_scenarios
                )
            case Purpose.TRANSLATE:
                return ModelChoice(
                    self.atalaya_llm_model_translate,
                    self.atalaya_llm_effort_translate,
                    self.atalaya_llm_max_tokens_translate,
                )
            case Purpose.REPORT:
                return ModelChoice(
                    self.atalaya_llm_model_report,
                    self.atalaya_llm_effort_report,
                    self.atalaya_llm_max_tokens_report,
                )


@dataclass(frozen=True)
class Thresholds:
    """Umbrales calibrados (research.md §18)."""

    same_fact: float
    same_fact_window_days: int
    positives: int | None = None
    provisional: bool = False


def load_thresholds(path: Path) -> Thresholds | None:
    """Umbrales calibrados, o `None` ("sin calibrar") si falta el archivo o algún valor."""
    if not path.is_file():
        return None
    with path.open("rb") as fh:
        data = tomllib.load(fh)
    try:
        return Thresholds(
            same_fact=float(data["same_fact"]),
            same_fact_window_days=int(data["same_fact_window_days"]),
            positives=int(data["positives"]) if "positives" in data else None,
            provisional=data.get("status") == "provisional",
        )
    except KeyError:
        return None
