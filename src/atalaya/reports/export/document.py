"""Objeto común de exportación (contracts/report-export.md): Markdown y PDF se generan del mismo
`ExportDocument`, construido justo después de una verificación correcta (FR-035).

Las referencias se numeran en el orden del informe; los escenarios, indicadores y la
configuración salen de la instantánea, que es inmutable.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime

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
from atalaya.reports.verification import live_claims

SECTION_ORDER = [s for s in ClaimSection]


@dataclass(frozen=True)
class Reference:
    number: int
    quote: str
    document: Document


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


def build(session: Session, report: Report) -> ExportDocument:
    snapshot = session.get(ReportSnapshot, report.snapshot_id) if report.snapshot_id else None
    model = session.get(ModelCall, report.model_call_id) if report.model_call_id else None
    doc = ExportDocument(report=report, snapshot=snapshot.payload if snapshot else {}, model=model)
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
                ref = Reference(number=number, quote=citation.quote, document=citation.document)
                refs.append(ref)
                doc.references.append(ref)
            items.append(ExportClaim(claim=claim, references=refs))
        doc.sections[section] = items
    return doc
