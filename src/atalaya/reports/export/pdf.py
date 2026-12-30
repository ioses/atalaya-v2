"""Exportación a PDF con WeasyPrint (T085; research.md §13; contracts/report-export.md).

Se genera desde la plantilla HTML de impresión con el mismo `ExportDocument` que el Markdown.
"""

from __future__ import annotations

from weasyprint import HTML  # type: ignore[import-untyped]

from atalaya.reports.export.document import ExportDocument
from atalaya.web.templating import environment


def render_print_html(document: ExportDocument) -> str:
    template = environment(document.report.language).get_template("reports/print.html")
    return template.render(doc=document, lang=document.report.language)


def render_pdf(document: ExportDocument) -> bytes:
    pdf: bytes = HTML(string=render_print_html(document)).write_pdf()
    return pdf
