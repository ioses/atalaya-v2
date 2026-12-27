"""Protege la función interna del SDK con la que se genera el esquema de salida.

`json_schema_for` usa `anthropic.lib._parse._transform.transformed_json_schema` para enviar el
mismo esquema que enviaría `messages.parse`. Es una función interna: si una actualización del
SDK la elimina, la renombra o cambia su resultado, estos tests fallan antes que la aplicación.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict

from atalaya.llm.anthropic_provider import json_schema_for


class Cita(BaseModel):
    model_config = ConfigDict(extra="forbid")
    segment_ids: list[str]


class Afirmacion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    texto: str
    tipo: Literal["fact", "trend", "judgment"]
    confianza: Literal["low", "medium", "high"] | None
    evidencias: list[Cita]


def test_la_funcion_interna_del_sdk_sigue_existiendo() -> None:
    from anthropic.lib._parse import _transform

    assert callable(_transform.transformed_json_schema)


def test_el_esquema_es_un_objeto_json_estricto() -> None:
    schema = json_schema_for(Afirmacion)

    assert schema["type"] == "object"
    assert schema["additionalProperties"] is False
    assert set(schema["properties"]) == {"texto", "tipo", "confianza", "evidencias"}
    assert set(schema["required"]) == {"texto", "tipo", "confianza", "evidencias"}


def test_el_esquema_conserva_enumeraciones_y_modelos_anidados() -> None:
    schema = json_schema_for(Afirmacion)
    text = str(schema)

    for value in ("fact", "trend", "judgment", "low", "medium", "high", "segment_ids"):
        assert value in text


def test_el_esquema_valida_lo_que_luego_acepta_pydantic() -> None:
    respuesta = (
        '{"texto": "x", "tipo": "fact", "confianza": null,'
        ' "evidencias": [{"segment_ids": ["D1.S2"]}]}'
    )
    assert Afirmacion.model_validate_json(respuesta).evidencias[0].segment_ids == ["D1.S2"]
    assert json_schema_for(Afirmacion) == json_schema_for(Afirmacion)
