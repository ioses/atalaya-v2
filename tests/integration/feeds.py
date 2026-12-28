"""Feeds y páginas de prueba (contenido escrito para los tests, con fechas relativas a hoy)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from html import escape


@dataclass
class Item:
    title: str
    link: str
    days_ago: int | None = 1
    summary: str = ""
    content: str | None = None
    language: str | None = None


def _when(days_ago: int) -> datetime:
    return datetime.now(UTC).replace(microsecond=0) - timedelta(days=days_ago)


def rss(items: list[Item], language: str = "en") -> str:
    entries = []
    for it in items:
        parts = [f"<title>{escape(it.title)}</title>", f"<link>{escape(it.link)}</link>"]
        if it.days_ago is not None:
            parts.append(f"<pubDate>{format_datetime(_when(it.days_ago))}</pubDate>")
        parts.append(f"<description>{escape(it.summary)}</description>")
        if it.content is not None:
            parts.append(f"<content:encoded><![CDATA[{it.content}]]></content:encoded>")
        if it.language:
            parts.append(f"<dc:language>{it.language}</dc:language>")
        entries.append("<item>" + "".join(parts) + "</item>")
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/"'
        ' xmlns:dc="http://purl.org/dc/elements/1.1/"><channel>'
        f"<title>Fuente de prueba</title><link>https://fuente.example/</link>"
        f"<language>{language}</language>" + "".join(entries) + "</channel></rss>"
    )


def atom(items: list[Item]) -> str:
    entries = []
    for it in items:
        updated = _when(it.days_ago or 0).isoformat()
        content = it.content if it.content is not None else it.summary
        entries.append(
            f'<entry><title>{escape(it.title)}</title><link href="{escape(it.link)}"/>'
            f"<id>{escape(it.link)}</id><updated>{updated}</updated>"
            f'<content type="html">{escape(content)}</content></entry>'
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?><feed xmlns="http://www.w3.org/2005/Atom" '
        'xml:lang="en-US"><title>Atom de prueba</title><id>tag:prueba</id>'
        f"<updated>{_when(0).isoformat()}</updated>" + "".join(entries) + "</feed>"
    )


def article_page(title: str, paragraphs: list[str]) -> str:
    body = "".join(f"<p>{escape(p)}</p>" for p in paragraphs)
    return (
        f"<html><head><title>{escape(title)}</title></head><body>"
        "<nav><a href='/'>Inicio</a> <a href='/contacto'>Contacto</a></nav>"
        f"<article><h1>{escape(title)}</h1>{body}</article>"
        "<footer>© Fuente de prueba</footer></body></html>"
    )


def date_days_ago(days: int) -> str:
    return _when(days).date().isoformat()
