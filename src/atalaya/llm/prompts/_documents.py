"""Documentos como dato no fiable para los prompts (contracts/llm-outputs.md, entrada común)."""

from __future__ import annotations

from atalaya.db.models import Document
from atalaya.llm.untrusted import Segment, render_document, segment_id

# Cada documento se envía recortado a sus primeras frases para acotar los tokens (research §8).
MAX_SEGMENTS_PER_DOCUMENT = 40


def sent_segments(document: Document) -> list[Segment]:
    return [
        Segment(s.idx, document.content[s.start_char : s.end_char])
        for s in document.segments[:MAX_SEGMENTS_PER_DOCUMENT]
    ]


def sent_segment_ids(document: Document) -> set[str]:
    return {segment_id(document.id, s.index) for s in sent_segments(document)}


def render(document: Document) -> str:
    title = document.title.strip()
    segments = sent_segments(document)
    if title:
        # El título va como frase 0: el modelo lo ve, pero no se puede citar.
        segments = [Segment(0, title), *segments]
    return render_document(
        document_id=document.id,
        source_name=document.source.name,
        language=document.language,
        retrieved_at=document.retrieved_at,
        segments=segments,
    )
