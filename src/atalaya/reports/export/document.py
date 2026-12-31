"""Objeto común de exportación (contracts/report-export.md): Markdown y PDF se generan del mismo
`ExportDocument`, construido justo después de una verificación correcta (FR-035).

Las referencias se numeran en el orden del informe; los escenarios, indicadores y la
configuración salen de la instantánea, que es inmutable. El cuerpo y los anexos se reparten como
dice `atalaya.reports.length` (FR-026).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from atalaya.db.models import (
    Claim,
    ClaimAuthorship,
    ClaimSection,
    Document,
    ModelCall,
    Report,
    ReportSnapshot,
)
from atalaya.reports.length import ANNEX_SECTIONS, key_signposts
from atalaya.reports.snapshot import source_reliability
from atalaya.reports.verification import live_claims

SECTION_ORDER = [s for s in ClaimSection]


# Credibilidad 6 de la escala Admiralty: "no se puede juzgar". Se usa para un documento que no
# es evidencia de ninguna señal del informe (p. ej. citado solo por el analista).
UNJUDGED = 6


@dataclass(frozen=True)
class Reference:
    number: int
    quote: str
    document: Document
    # Valoración Admiralty: fiabilidad de la fuente (A–F) y credibilidad de la señal (1–6),
    # p. ej. "C3"; si el documento apoya señales con credibilidades distintas, "C2/C3".
    rating: str


@dataclass(frozen=True)
class ExportClaim:
    claim: Claim
    references: list[Reference]

    @property
    def by_analyst(self) -> bool:
        return self.claim.authorship != ClaimAuthorship.SYSTEM


@dataclass
class ExportDocument:
    report: Report
    snapshot: dict[str, object]
    model: ModelCall | None
    sections: dict[ClaimSection, list[ExportClaim]] = field(default_factory=dict)
    references: list[Reference] = field(default_factory=list)
    # Fiabilidad guardada con el informe, por id de fuente (instantánea o su anexo).
    reliability: dict[int, str] = field(default_factory=dict)

    def reliability_of(self, document: Document) -> str:
        """La guardada con el informe; la actual solo si el informe no la guardó."""
        return self.reliability.get(document.source_id, document.source.reliability.value)

    @property
    def body_sections(self) -> dict[ClaimSection, list[ExportClaim]]:
        """Secciones del cuerpo (FR-026): todas salvo las que van a anexos."""
        return {k: v for k, v in self.sections.items() if k not in ANNEX_SECTIONS}

    @property
    def methodology_claims(self) -> list[ExportClaim]:
        return self.sections.get(ClaimSection.METHODOLOGY, [])

    @property
    def scenario_set(self) -> dict[str, Any]:
        value = self.snapshot.get("scenario_set")
        return value if isinstance(value, dict) else {}

    @property
    def key_signposts(self) -> list[tuple[dict[str, Any], dict[str, Any]]]:
        return key_signposts(self.scenario_set)

    @property
    def sources(self) -> list[Document]:
        seen: dict[int, Document] = {}
        for ref in self.references:
            seen.setdefault(ref.document.id, ref.document)
        return list(seen.values())

    @property
    def cutoff(self) -> datetime:
        return self.report.cutoff_at


def slug(value: str) -> str:
    ascii_value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_value.lower()).strip("-") or "tema"


def filename(report: Report, extension: str) -> str:
    return (
        f"informe-{slug(report.topic.name)}-{report.language}-"
        f"{report.cutoff_at.strftime('%Y-%m-%d')}.{extension}"
    )


def _credibility_by_document(snapshot: dict[str, object]) -> dict[int, list[int]]:
    """Credibilidades de las señales de la instantánea que tienen cada documento como evidencia."""
    found: dict[int, set[int]] = {}
    signals = snapshot.get("signals", [])
    for signal in signals if isinstance(signals, list) else []:
        for evidence in signal["evidence"]:
            found.setdefault(int(evidence["document_id"]), set()).add(int(signal["credibility"]))
    return {doc_id: sorted(values) for doc_id, values in found.items()}


def build(session: Session, report: Report) -> ExportDocument:
    snapshot = session.get(ReportSnapshot, report.snapshot_id) if report.snapshot_id else None
    model = session.get(ModelCall, report.model_call_id) if report.model_call_id else None
    doc = ExportDocument(report=report, snapshot=snapshot.payload if snapshot else {}, model=model)
    if snapshot is not None:
        doc.reliability = source_reliability(session, snapshot)
    credibility = _credibility_by_document(doc.snapshot)
    number = 0
    claims = live_claims(report)
    for section in SECTION_ORDER:
        items = []
        for claim in sorted(
            (c for c in claims if c.section == section), key=lambda c: (c.position, c.id)
        ):
            refs = []
            for citation in claim.citations:
                if citation.document is None:  # imposible tras una verificación correcta
                    continue
                number += 1
                letter = doc.reliability_of(citation.document)
                values = credibility.get(citation.document.id) or [UNJUDGED]
                ref = Reference(
                    number=number,
                    quote=citation.quote,
                    document=citation.document,
                    rating="/".join(f"{letter}{v}" for v in values),
                )
                refs.append(ref)
                doc.references.append(ref)
            items.append(ExportClaim(claim=claim, references=refs))
        doc.sections[section] = items
    return doc
