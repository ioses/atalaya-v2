"""Edición, eliminación (lógica) y adición de afirmaciones por el analista (T083; FR-031, FR-031a).

Las citas llegan solo como identificadores de frase (`D{doc}.S{n}`), una cita por línea o
separadas por `;`; el texto de la cita lo copia el sistema. Cada cambio queda en `claim_edits` y
vuelve a pasar el verificador. Un juicio sin confianza se rechaza (422) sin cambiar nada; un
hecho sin cita o con frases inválidas se guarda y deja el informe bloqueado con el fallo visible.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from atalaya.config import Settings
from atalaya.db.models import (
    Claim,
    ClaimAuthorship,
    ClaimEdit,
    ClaimEditAction,
    ClaimKind,
    ClaimSection,
    Level,
    Report,
)
from atalaya.i18n import N_, Message
from atalaya.reports.verification import build_citation, verify_report
from atalaya.reports.verifier import Failure

KINDS = {k.value for k in ClaimKind}
LEVELS = {level.value for level in Level}
SECTIONS = {s.value for s in ClaimSection}


class InvalidClaim(ValueError):
    def __init__(self, errors: dict[str, Message]) -> None:
        super().__init__("; ".join(e.msgid for e in errors.values()))
        self.errors = errors


@dataclass(frozen=True)
class ClaimInput:
    text: str
    kind: str
    confidence: str
    citations: str
    section: str = ""


def parse_citations(raw: str) -> list[list[str]]:
    """Una cita por línea (o separadas por `;`), identificadores separados por espacios o comas."""
    citations = []
    for chunk in re.split(r"[\n;]+", raw):
        ids = [i for i in re.split(r"[\s,]+", chunk) if i]
        if ids:
            citations.append(ids)
    return citations


def claim_state(claim: Claim) -> dict[str, object]:
    return {
        "section": claim.section.value,
        "text": claim.text,
        "kind": claim.kind.value,
        "confidence": claim.confidence.value if claim.confidence else None,
        "citations": [list(c.segment_ids) for c in claim.citations],
    }


def _validate(data: ClaimInput, *, need_section: bool) -> dict[str, Message]:
    errors: dict[str, Message] = {}
    if need_section and data.section.strip() not in SECTIONS:
        errors["section"] = Message(N_("Elige la sección de la afirmación."))
    if not data.text.strip():
        errors["text"] = Message(N_("La afirmación necesita un texto."))
    kind = data.kind.strip()
    confidence = data.confidence.strip()
    if kind not in KINDS:
        errors["kind"] = Message(N_("Elige el tipo: hecho, tendencia o juicio."))
    if confidence and confidence not in LEVELS:
        errors["confidence"] = Message(N_("Elige la confianza: baja, media o alta."))
    elif kind == ClaimKind.JUDGMENT and not confidence:
        errors["confidence"] = Message(
            N_("Un juicio necesita su nivel de confianza: baja, media o alta.")
        )
    return errors


class ClaimEditor:
    def __init__(self, session: Session, settings: Settings) -> None:
        self._session = session
        self._settings = settings

    def _apply(self, claim: Claim, data: ClaimInput) -> None:
        kind = ClaimKind(data.kind.strip())
        confidence = data.confidence.strip()
        claim.text = data.text.strip()
        claim.kind = kind
        claim.confidence = Level(confidence) if confidence else None
        claim.citations = [
            build_citation(self._session, ids) for ids in parse_citations(data.citations)
        ]

    def _record(
        self,
        claim: Claim,
        action: ClaimEditAction,
        before: dict[str, object] | None,
        after: dict[str, object] | None,
    ) -> None:
        self._session.add(ClaimEdit(claim_id=claim.id, action=action, before=before, after=after))

    def edit(self, claim: Claim, data: ClaimInput) -> list[Failure]:
        if claim.deleted_at is not None:
            raise InvalidClaim({"claim": Message(N_("Esta afirmación ya se eliminó."))})
        errors = _validate(data, need_section=False)
        if errors:
            raise InvalidClaim(errors)
        before = claim_state(claim)
        self._apply(claim, data)
        if claim.authorship == ClaimAuthorship.SYSTEM:
            claim.authorship = ClaimAuthorship.ANALYST_EDITED
        self._session.flush()
        self._record(claim, ClaimEditAction.EDIT, before, claim_state(claim))
        return verify_report(self._session, claim.report, self._settings)

    def delete(self, claim: Claim, now: datetime | None = None) -> list[Failure]:
        if claim.deleted_at is None:
            claim.deleted_at = now or datetime.now(UTC)
            self._record(claim, ClaimEditAction.DELETE, claim_state(claim), None)
        return verify_report(self._session, claim.report, self._settings)

    def add(self, report: Report, data: ClaimInput) -> tuple[Claim, list[Failure]]:
        errors = _validate(data, need_section=True)
        if errors:
            raise InvalidClaim(errors)
        section = ClaimSection(data.section.strip())
        position = 1 + max((c.position for c in report.claims if c.section == section), default=0)
        claim = Claim(
            section=section,
            position=position,
            text="",
            kind=ClaimKind.FACT,
            authorship=ClaimAuthorship.ANALYST_WRITTEN,
        )
        self._apply(claim, data)
        report.claims.append(claim)
        self._session.flush()
        self._record(claim, ClaimEditAction.ADD, None, claim_state(claim))
        return claim, verify_report(self._session, report, self._settings)
