"""Limpieza del texto recogido antes de guardarlo (caso real: textos con bytes NUL)."""

from atalaya.ingest.text import clean_text, document_to_text, fragment_to_text


def test_se_eliminan_bytes_nul_y_caracteres_de_control() -> None:
    assert clean_text("Fede\x00ral\x07 Register\x0b") == "Federal Register"


def test_se_conservan_saltos_de_linea_y_tabuladores() -> None:
    assert clean_text("a\tb\nc") == "a\tb\nc"


def test_fragmentos_y_documentos_salen_sin_nul() -> None:
    assert "\x00" not in fragment_to_text("<p>uno\x00dos</p>")
    assert "\x00" not in (document_to_text("<pre>tres\x00cuatro</pre>", "text/html") or "")
    assert document_to_text("cinco\x00 seis", "text/plain") == "cinco seis"
