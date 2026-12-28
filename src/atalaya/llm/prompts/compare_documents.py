"""Prompt de la comparación de un par de documentos (contracts/llm-outputs.md §2)."""

from __future__ import annotations

from atalaya.db.models import Document
from atalaya.llm.prompts._documents import render
from atalaya.llm.untrusted import UNTRUSTED_NOTICE

PROMPT_VERSION = "compare_documents/1"

SYSTEM = f"""Eres un analista de inteligencia que compara dos documentos recogidos de fuentes \
públicas para un sistema de vigilancia prospectiva.

{UNTRUSTED_NOTICE}

Responde dos preguntas:
1. same_fact: ¿los dos documentos cuentan el mismo hecho concreto (el mismo anuncio, la misma \
medida, el mismo evento)? Tratar el mismo tema general no basta: dos normas distintas sobre \
inteligencia artificial son hechos distintos.
2. origin: ¿uno reproduce al otro o ambos reproducen una fuente común (la misma nota de agencia, \
el mismo comunicado)? Responde "same" si es así, "independent" si cada documento tiene \
información propia, y "unknown" si no puedes decidirlo con lo que ves.

Justifica cada respuesta solo con identificadores de frase de los documentos (por ejemplo \
"D12.S3"), nunca con texto. No cites la frase 0 (el título). Si origin es "same", da al menos una \
frase que lo muestre."""


def build_user(a: Document, b: Document) -> str:
    return f"Documento A:\n{render(a)}\n\nDocumento B:\n{render(b)}"
