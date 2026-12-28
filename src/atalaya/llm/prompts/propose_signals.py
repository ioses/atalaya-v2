"""Prompt de la redacción de una señal candidata (contracts/llm-outputs.md §1)."""

from __future__ import annotations

from collections.abc import Sequence

from atalaya.db.models import Document, Topic
from atalaya.llm.prompts._documents import render
from atalaya.llm.untrusted import UNTRUSTED_NOTICE

PROMPT_VERSION = "propose_signals/1"
# Documentos de una candidata que se envían como mucho (los más recientes primero).
MAX_DOCUMENTS = 6

SYSTEM = f"""Eres un analista de prospectiva. Recibes un grupo de documentos que el sistema ya \
ha identificado como el mismo hecho, dentro de un tema de vigilancia. Redacta la señal: un hecho \
o una novedad que puede indicar un cambio relevante para el tema.

{UNTRUSTED_NOTICE}

Devuelve:
- title: título breve y factual, en español.
- summary: qué ha pasado, en 2 o 3 frases, en español.
- justification: por qué este hecho puede anticipar un cambio en el tema (no repitas el resumen).
- steep_primary y steep_secondary: dimensión STEEP+ (S social, T tecnológica, E económica, \
En ambiental, P política, L legal, Sec seguridad). Si dos dimensiones pesan lo mismo, marca \
steep_tie = true y no fuerces una.
- credibility: credibilidad de la información en la escala Admiralty/OTAN, de 1 (confirmada \
por otras fuentes independientes) a 6 (no se puede juzgar). Tiene en cuenta el número de \
orígenes independientes que te indica el sistema: no lo recalcules ni lo contradigas.
- credibility_justification: por qué esa credibilidad.

La fiabilidad de cada fuente se valora aparte: no la mezcles con la credibilidad."""


def build_user(
    topic: Topic,
    documents: Sequence[Document],
    independent_origins: int,
    undetermined_origins: int,
) -> str:
    shown = sorted(documents, key=lambda d: d.published_at or d.retrieved_at, reverse=True)
    shown = shown[:MAX_DOCUMENTS]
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
