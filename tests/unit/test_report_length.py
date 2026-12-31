"""Indicadores clave del cuerpo del informe (FR-026)."""

from atalaya.reports.length import key_signposts


def _sc(name: str, signposts: list[dict[str, object]]) -> dict[str, object]:
    return {"name": name, "signposts": signposts}


def test_indicadores_clave_segun_la_marca_del_analista() -> None:
    a = {"observable": "a", "threshold": "1", "tracking_source": "x", "key": False}
    b = {"observable": "b", "threshold": "1", "tracking_source": "x", "key": True}
    c = {"observable": "c", "threshold": "1", "tracking_source": "x", "key": True}
    keys = key_signposts({"scenarios": [_sc("uno", [a, b, c]), _sc("dos", [a])]})
    assert [(sc["name"], g["observable"]) for sc, g in keys] == [("uno", "b"), ("uno", "c")]


def test_instantaneas_sin_marca_usan_el_primero_de_cada_escenario() -> None:
    a = {"observable": "a", "threshold": "1", "tracking_source": "x"}
    b = {"observable": "b", "threshold": "1", "tracking_source": "x"}
    keys = key_signposts({"scenarios": [_sc("uno", [a, b]), _sc("dos", [b])]})
    assert [(sc["name"], g["observable"]) for sc, g in keys] == [("uno", "a"), ("dos", "b")]
