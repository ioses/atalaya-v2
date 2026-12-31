"""Instantánea de las entradas de un informe (T082; data-model.md: report_snapshots.payload;
FR-033, SC-008).

Copia lo que el informe usó tal como estaba al generarlo: señales con sus evidencias revisadas,
drivers, ejes y polos, escenarios con supuestos e indicadores (en el idioma del informe: el
conjunto original o su traducción validada), fecha de corte, proveedor, modelo
y esfuerzo configurados para cada propósito, modelo real de cada elemento, versiones de los
prompts, umbrales calibrados y versión de la app. La base rechaza cualquier `UPDATE`.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from importlib.metadata import PackageNotFoundError, version

from sqlalchemy import select
from sqlalchemy.orm import Session

from atalaya.config import Purpose, Settings, load_thresholds
from atalaya.db.models import (
    Document,
    Driver,
    ModelCall,
    Report,
    ReportSnapshot,
    ReportSnapshotAddendum,
    ScenarioSet,
    Signal,
)
from atalaya.llm.prompts import (
    compare_documents,
    generate_report,
    propose_drivers,
    propose_scenarios,
    propose_signals,
    translate_scenarios,
)
from atalaya.reports.verification import rules_from

SNAPSHOT_PURPOSES = (
    Purpose.SIGNALS,
    Purpose.DRIVERS,
    Purpose.SCENARIOS,
    Purpose.TRANSLATE,
    Purpose.REPORT,
)


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _app_version() -> str:
    try:
        return version("atalaya")
    except PackageNotFoundError:  # pragma: no cover - el paquete siempre está instalado
        return "desconocida"


def build_payload(
    session: Session,
    *,
    report: Report,
    settings: Settings,
    signals: Sequence[tuple[Signal, Sequence[Document]]],
    drivers: Sequence[Driver],
    scenario_set: ScenarioSet,
) -> dict[str, object]:
    def model_of(call_id: int | None) -> str | None:
        call = session.get(ModelCall, call_id) if call_id else None
        return call.model if call else None

    thresholds = load_thresholds(settings.config_dir / "thresholds.toml")
    report_call = session.get(ModelCall, report.model_call_id) if report.model_call_id else None
    s = scenario_set
    return {
        "report_id": report.id,
        "topic": {"id": report.topic_id, "name": report.topic.name},
        "language": report.language,
        "cutoff_at": report.cutoff_at.isoformat(),
        "provider": settings.atalaya_llm_provider,
        "models": {
            p.value: {"model": settings.model_for(p).model, "effort": settings.model_for(p).effort}
            for p in SNAPSHOT_PURPOSES
        },
        "report_model_call": {
            "id": report_call.id,
            "model": report_call.model,
            "effort": report_call.effort,
        }
        if report_call
        else None,
        "signals": [
            {
                "id": sig.id,
                "title": sig.title,
                "summary": sig.summary,
                "steep_primary": sig.steep_primary.value,
                "credibility": sig.credibility,
                "credibility_justification": sig.credibility_justification,
                "credibility_justification_by": sig.credibility_justification_by.value,
                "independent_origins": sig.independent_origins,
                "authored_by": sig.authored_by.value,
                "model_call_id": sig.model_call_id,
                "model": model_of(sig.model_call_id),
                "evidence": [
                    {
                        "document_id": d.id,
                        "source": d.source.name,
                        "url": d.url,
                        "language": d.language,
                        "published_at": _iso(d.published_at),
                        "retrieved_at": d.retrieved_at.isoformat(),
                    }
                    for d in docs
                ],
            }
            for sig, docs in signals
        ],
        "drivers": [
            {
                "id": d.id,
                "name": d.name,
                "description": d.description,
                "impact": d.impact,
                "impact_justification": d.impact_justification,
                "uncertainty": d.uncertainty,
                "uncertainty_justification": d.uncertainty_justification,
                "authored_by": d.authored_by.value,
                "model_call_id": d.model_call_id,
                "model": model_of(d.model_call_id),
                "signal_ids": [sig.id for sig in d.signals],
            }
            for d in drivers
        ],
        "scenario_set": {
            "id": s.id,
            "language": s.language,
            "translation_of_id": s.translation_of_id,
            "focal_question": s.focal_question,
            "horizon_year": s.horizon_year,
            "axis_a": {
                "driver_id": s.axis_a_driver_id,
                "name": s.axis_a_name,
                "pole_1": s.axis_a_pole_1,
                "pole_2": s.axis_a_pole_2,
            },
            "axis_b": {
                "driver_id": s.axis_b_driver_id,
                "name": s.axis_b_name,
                "pole_1": s.axis_b_pole_1,
                "pole_2": s.axis_b_pole_2,
            },
            "correlation_warning": s.correlation_warning,
            "model_call_id": s.model_call_id,
            "model": model_of(s.model_call_id),
            "scenarios": [
                {
                    "id": sc.id,
                    "pole_a": sc.pole_a,
                    "pole_b": sc.pole_b,
                    "name": sc.name,
                    "narrative": sc.narrative,
                    "logic": sc.logic,
                    "implications": sc.implications,
                    "plausibility": sc.plausibility.value if sc.plausibility else None,
                    "plausibility_justification": sc.plausibility_justification,
                    "assumptions": [
                        {"text": a.text, "confidence": a.confidence.value} for a in sc.assumptions
                    ],
                    "signposts": [
                        {
                            "observable": g.observable,
                            "threshold": g.threshold,
                            "tracking_source": g.tracking_source,
                            "key": g.is_key,
                        }
                        for g in sc.signposts
                    ],
                    "signal_ids": [sig.id for sig in sc.signals],
                }
                for sc in s.scenarios
            ],
        },
        "prompt_versions": {
            Purpose.SIGNALS.value: propose_signals.PROMPT_VERSION,
            Purpose.COMPARE.value: compare_documents.PROMPT_VERSION,
            Purpose.DRIVERS.value: propose_drivers.PROMPT_VERSION,
            Purpose.SCENARIOS.value: propose_scenarios.PROMPT_VERSION,
            Purpose.TRANSLATE.value: translate_scenarios.PROMPT_VERSION,
            Purpose.REPORT.value: generate_report.PROMPT_VERSION,
        },
        "thresholds": {
            "same_fact": thresholds.same_fact,
            "same_fact_window_days": thresholds.same_fact_window_days,
            "positives": thresholds.positives,
            "provisional": thresholds.provisional,
        }
        if thresholds
        else None,
        "verifier": {
            "min_quote_chars": rules_from(settings).min_quote_chars,
            "max_segments_per_citation": rules_from(settings).max_segments,
        },
        # Fiabilidad (A–F) de las fuentes del tema y de las de su evidencia, por id de fuente.
        "source_reliability": {
            str(src.id): src.reliability.value
            for src in sorted(
                {*report.topic.sources, *(d.source for _, docs in signals for d in docs)},
                key=lambda x: x.id,
            )
        },
        "report_length_words": [settings.report_min_words, settings.report_max_words],
        "degraded_sources": list(report.degraded_sources),
        "dominance_topic": (report.dominance_warning or {}).get("topic"),
        "app_version": _app_version(),
    }


def source_reliability(session: Session, snapshot: ReportSnapshot) -> dict[int, str]:
    """Fiabilidad de las fuentes guardada con el informe: en la instantánea o, en los informes
    generados antes de que la guardara, en su anexo. Vacía si no está en ninguno."""
    stored = snapshot.payload.get("source_reliability")
    if stored is None:
        stored = session.scalar(
            select(ReportSnapshotAddendum.value).where(
                ReportSnapshotAddendum.snapshot_id == snapshot.id,
                ReportSnapshotAddendum.key == "source_reliability",
            )
        )
    return {int(k): str(v) for k, v in (stored or {}).items()} if isinstance(stored, dict) else {}
