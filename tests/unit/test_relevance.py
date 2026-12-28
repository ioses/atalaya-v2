"""T038: relevancia por palabra clave completa (research.md §6, FR-007)."""

from atalaya.ingest.relevance import Keyword, matching_keywords

KEYWORDS = [
    Keyword("Estados Unidos", "es"),
    Keyword("EE.UU.", "es"),
    Keyword("I+D+i", "es"),
    Keyword("U.S.", "en"),
    Keyword("artificial intelligence", "en"),
    Keyword("embargo américain", "fr"),
]


def test_coincidencia_por_palabra_completa_sin_distinguir_mayusculas() -> None:
    assert matching_keywords("ESTADOS UNIDOS endurece su postura", KEYWORDS, "es") == [
        "Estados Unidos"
    ]
    assert matching_keywords("Artificial   Intelligence in public services", KEYWORDS, "en") == [
        "artificial intelligence"
    ]


def test_no_coincide_dentro_de_otra_palabra() -> None:
    assert matching_keywords("Los estadosunidosenses", KEYWORDS, "es") == []
    assert matching_keywords("bus.service usage", KEYWORDS, "en") == []


def test_siglas_con_puntos_funcionan_con_y_sin_espacios() -> None:
    assert matching_keywords("Según EE.UU., la medida sigue.", KEYWORDS, "es") == ["EE.UU."]
    assert matching_keywords("Según EE. UU. la medida sigue.", KEYWORDS, "es") == ["EE.UU."]
    assert matching_keywords("The U.S. Treasury acted.", KEYWORDS, "en") == ["U.S."]
    assert matching_keywords("The U.S.-Cuba talks", KEYWORDS, "en") == ["U.S."]


def test_siglas_con_signos_coinciden_enteras() -> None:
    assert matching_keywords("Financiación de I+D+i en 2027", KEYWORDS, "es") == ["I+D+i"]
    assert matching_keywords("Financiación de I+D en 2027", KEYWORDS, "es") == []


def test_se_usan_palabras_clave_es_en_y_del_idioma_del_documento() -> None:
    french = "L'embargo américain contre Cuba et les États-Unis (U.S.)"
    assert matching_keywords(french, KEYWORDS, "fr") == ["U.S.", "embargo américain"]
    assert matching_keywords("embargo américain", KEYWORDS, "de") == []


def test_normalizacion_unicode_nfc() -> None:
    decomposed = "embargo ame\u0301ricain"
    assert matching_keywords(decomposed, KEYWORDS, "fr") == ["embargo américain"]
