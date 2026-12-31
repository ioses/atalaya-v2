"""Generación del informe trazable (T081; FR-026–FR-034, FR-037a; contracts/llm-outputs.md §5).

1. Valida la petición sin llamar al modelo: idioma, conjunto validado del tema (en el idioma del
   informe: el original o su traducción validada; si no la hay, se bloquea) y fecha de corte.
2. Filtra las entradas: señales aceptadas con evidencia revisada recogida en la fecha de corte o
   antes (sin documentos pendientes de revisión), drivers validados y el conjunto validado.
   Sin evidencia → `InvalidReportRequest` (422), sin llamada.
3. Llama al modelo. Si falla, `ModelUnavailableError`: la llamada queda registrada y no se
   guarda ningún informe.
4. Guarda informe, afirmaciones y citas (copiadas del contenido guardado), la instantánea y el
   resultado de la verificación: `verified` o `blocked`.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime, time

from sqlalchemy import select
from sqlalchemy.orm import Session

from atalaya.analysis.drivers import accepted_signals
from atalaya.analysis.scenarios import InvalidScenarioSet
from atalaya.analysis.translations import set_for_language
from atalaya.config import Purpose, Settings
from atalaya.db.models import (
    Claim,
    ClaimAuthorship,
    ClaimKind,
    ClaimSection,
    Document,
    Driver,
    DriverStatus,
    Level,
    Report,
    ReportSnapshot,
    ReportStatus,
    ScenarioSet,
    ScenarioSetStatus,
    Signal,
    SourceStatus,
    Topic,
)
from atalaya.i18n import N_, Message
from atalaya.llm.prompts import generate_report
from atalaya.llm.router import ModelRouter
from atalaya.llm.schemas import ReportDraft
from atalaya.reports.snapshot import build_payload
from atalaya.reports.verification import build_citation, pending_review_documents, verify_report
from atalaya.topics.service import dominant_source

LANGUAGES = ("es", "en")


class InvalidReportRequest(ValueError):
    def __init__(self, errors: dict[str, Message]) -> None:
        super().__init__("; ".join(e.msgid for e in errors.values()))
        self.errors = errors


@dataclass(frozen=True)
class ReportRequest:
    scenario_set_id: str
    language: str
    cutoff: str  # vacío → el momento de generar (FR-027)


def parse_cutoff(raw: str, now: datetime) -> datetime | None:
    """`AAAA-MM-DD` (final del día) o `AAAA-MM-DDTHH:MM`, en UTC; vacío → `now`."""
    value = raw.strip()
    if not value:
        return now
    try:
        if len(value) == 10:
            return datetime.combine(datetime.fromisoformat(value).date(), time.max, tzinfo=UTC)
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)


@dataclass(frozen=True)
class ReportInputs:
    signals: list[tuple[Signal, list[Document]]]
    documents: list[Document]
    drivers: list[Driver]


def eligible_inputs(session: Session, topic: Topic, cutoff_at: datetime) -> ReportInputs:
    """Solo elementos validados y evidencias revisadas recogidas en la fecha de corte o antes
    (FR-027, FR-030, FR-032, SC-015)."""
    pending = pending_review_documents(session, topic.id)
    signals: list[tuple[Signal, list[Document]]] = []
    documents: dict[int, Document] = {}
    for signal in accepted_signals(session, topic):
        docs = sorted(
            (
                e.document
                for e in signal.evidence
                if e.reviewed
                and e.document.retrieved_at <= cutoff_at
                and e.document_id not in pending
            ),
            key=lambda d: d.id,
        )
        if docs:
            signals.append((signal, docs))
            documents.update((d.id, d) for d in docs)
    drivers = list(
        session.scalars(
            select(Driver)
            .where(Driver.topic_id == topic.id, Driver.status == DriverStatus.VALIDATED)
            .order_by(Driver.id)
        )
    )
    return ReportInputs(
        signals=signals, documents=sorted(documents.values(), key=lambda d: d.id), drivers=drivers
    )


class ReportGenerator:
    def __init__(self, session: Session, settings: Settings) -> None:
        self._session = session
        self._settings = settings

    def validate(
        self, topic: Topic, request: ReportRequest, now: datetime
    ) -> tuple[ScenarioSet, datetime, ReportInputs]:
        errors: dict[str, Message] = {}
        if request.language not in LANGUAGES:
            errors["language"] = Message(N_("Elige el idioma del informe: español o inglés."))
        raw_set = request.scenario_set_id.strip()
        scenario_set = self._session.get(ScenarioSet, int(raw_set)) if raw_set.isdigit() else None
        if (
            scenario_set is None
            or scenario_set.topic_id != topic.id
            or scenario_set.status != ScenarioSetStatus.VALIDATED
        ):
            errors["scenario_set_id"] = Message(
                N_("Elige un conjunto de escenarios validado de este tema.")
            )
        cutoff_at = parse_cutoff(request.cutoff, now)
        if cutoff_at is None:
            errors["cutoff"] = Message(N_("La fecha de corte no es válida."))
        if errors or scenario_set is None or cutoff_at is None:
            raise InvalidReportRequest(errors)
        # Los textos del analista van en el idioma del informe: original o traducción validada.
        try:
            scenario_set = set_for_language(self._session, scenario_set, request.language)
        except InvalidScenarioSet as exc:
            raise InvalidReportRequest(exc.errors) from exc
        inputs = eligible_inputs(self._session, topic, cutoff_at)
        if not inputs.documents:
            raise InvalidReportRequest(
                {
                    "cutoff": Message(
                        N_(
                            "No hay evidencia revisada recogida en la fecha de corte o antes: "
                            "no se genera el informe."
                        )
                    )
                }
            )
        return scenario_set, cutoff_at, inputs

    def generate(
        self, topic: Topic, request: ReportRequest, router: ModelRouter, now: datetime
    ) -> Report:
        scenario_set, cutoff_at, inputs = self.validate(topic, request, now)
        result = router.structured(
            Purpose.REPORT,
            system=generate_report.system_prompt(request.language),
            user=generate_report.build_user(
                topic=topic,
                language=request.language,
                cutoff_at=cutoff_at,
                scenario_set=scenario_set,
                drivers=inputs.drivers,
                signals=inputs.signals,
                documents=inputs.documents,
            ),
            schema=ReportDraft,
            related_type="topic",
            related_id=topic.id,
        )
        dominant = dominant_source(self._session, topic)
        report = Report(
            topic_id=topic.id,
            scenario_set_id=scenario_set.id,
            language=request.language,
            cutoff_at=cutoff_at,
            status=ReportStatus.DRAFT,
            degraded_sources=[s.name for s in topic.sources if s.status == SourceStatus.DEGRADED],
            dominance_warning={
                "topic": {"source": dominant[0], "percent": dominant[1]} if dominant else None,
                "citations": None,
            },
            model_call_id=result.model_call_id,
        )
        positions: dict[str, int] = defaultdict(int)
        for draft in result.parsed.claims:
            positions[draft.section] += 1
            claim = Claim(
                section=ClaimSection(draft.section),
                position=positions[draft.section],
                text=draft.text.strip(),
                kind=ClaimKind(draft.kind),
                confidence=Level(draft.confidence) if draft.confidence else None,
                authorship=ClaimAuthorship.SYSTEM,
            )
            claim.citations = [build_citation(self._session, e.segment_ids) for e in draft.evidence]
            report.claims.append(claim)
        self._session.add(report)
        self._session.flush()

        snapshot = ReportSnapshot(
            report_id=report.id,
            payload=build_payload(
                self._session,
                report=report,
                settings=self._settings,
                signals=inputs.signals,
                drivers=inputs.drivers,
                scenario_set=scenario_set,
            ),
        )
        self._session.add(snapshot)
        self._session.flush()
        report.snapshot_id = snapshot.id
        verify_report(self._session, report, self._settings)
        return report
