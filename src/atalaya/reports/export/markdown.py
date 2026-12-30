"""Exportación a Markdown (T084; contracts/report-export.md). Plantilla en el idioma del informe."""

from __future__ import annotations

from atalaya.reports.export.document import ExportDocument
from atalaya.web.templating import environment


def render_markdown(document: ExportDocument) -> str:
    template = environment(document.report.language).get_template("reports/export.md")
    return template.render(doc=document, lang=document.report.language)
