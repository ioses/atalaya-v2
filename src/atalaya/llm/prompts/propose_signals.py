"""Prompt de la redacción de una señal candidata (contracts/llm-outputs.md §1)."""

from __future__ import annotations

from collections.abc import Sequence

from atalaya.db.models import Document, Topic
from atalaya.llm.prompts._documents import render
from atalaya.llm.untrusted import UNTRUSTED_NOTICE

PROMPT_VERSION = "propose_signals/2"
# Documentos de una candidata que se envían como mucho (los más recientes primero).
MAX_DOCUMENTS = 6

SYSTEM = f"""Eres un analista de prospectiva. Recibes un grupo de documentos que el sistema ya \
ha identificado como el mismo hecho, dentro de un tema de vigilancia. Redacta la señal: un hecho \
o una novedad que puede indicar un cambio relevante para el tema.

{UNTRUSTED_NOTICE}

Bases solo en estos documentos:
- El título y la justificación describen el hecho propio del grupo, el que cuentan estos \
documentos. Si los documentos mencionan un hecho anterior como contexto (por ejemplo, \
"horas después del bombardeo…"), ese antecedente no es el título: el título es lo nuevo que \
aportan (las declaraciones, la reacción, la medida).
- Cada afirmación del título y de la justificación debe poder comprobarse en frases de estos \
documentos. Cita sus identificadores (por ejemplo "D12.S3"); no cites la frase 0 (el título del \
documento) ni frases de documentos que no estén aquí.

Devuelve:
- title: título breve y factual, en español.
- title_segment_ids: de 1 a 3 frases que sostienen el título.
- summary: qué ha pasado, en 2 o 3 frases, en español.
- justification: por qué este hecho puede anticipar un cambio en el tema (no repitas el resumen).
- justification_segment_ids: de 1 a 5 frases que sostienen la justificación.
- steep_primary y steep_secondary: dimensión STEEP+ (S social, T tecnológica, E económica, \
En ambiental, P política, L legal, Sec seguridad). Si dos dimensiones pesan lo mismo, marca \
steep_tie = true y no fuerces una.
- credibility: credibilidad de la información en la escala Admiralty/OTAN, de 1 (confirmada \
por otras fuentes independientes) a 6 (no se puede juzgar). Tiene en cuenta el número de \
orígenes independientes que te indica el sistema: no lo recalcules ni lo contradigas.
- credibility_justification: por qué esa credibilidad.

La fiabilidad de cada fuente se valora aparte: no la mezcles con la credibilidad."""


def shown_documents(documents: Sequence[Document]) -> list[Document]:
    """Documentos que se envían al modelo: los más recientes, como mucho MAX_DOCUMENTS."""
    shown = sorted(documents, key=lambda d: d.published_at or d.retrieved_at, reverse=True)
    return shown[:MAX_DOCUMENTS]


def build_user(
    topic: Topic,
    documents: Sequence[Document],
    independent_origins: int,
    undetermined_origins: int,
) -> str:
    shown = shown_documents(documents)
    lines = [
        f"Tema: {topic.name}",
        f"Descripción del tema: {topic.description}",
        f"Horizonte: {topic.horizon_year}",
        f"Documentos del grupo: {len(documents)} (se muestran {len(shown)}).",
        f"Orígenes independientes calculados por el sistema: {independent_origins}.",
        f"De ellos, orígenes indeterminados (se cuentan como uno): {undetermined_origins}.",
        "",
    ]
    lines += [render(d) for d in shown]
    return "\n".join(lines)
