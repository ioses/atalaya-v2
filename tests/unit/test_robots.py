"""T039: reglas de acceso robots.txt (research.md §4, FR-005)."""

import httpx
import pytest
import respx

from atalaya.ingest.robots import RobotsPolicy, RobotsUnavailable

UA = "AtalayaBot/0.1"
ROBOTS = "User-agent: *\nDisallow: /privado/\n\nUser-agent: AtalayaBot\nDisallow: /solo-bots/\n"


def _policy() -> RobotsPolicy:
    return RobotsPolicy(httpx.Client(), user_agent=UA)


def test_ruta_prohibida_no_se_permite(respx_mock: respx.MockRouter) -> None:
    respx_mock.get("https://ejemplo.org/robots.txt").respond(
        200, text="User-agent: *\nDisallow: /privado/\n"
    )
    policy = _policy()

    assert policy.allowed("https://ejemplo.org/noticias/1")
    assert not policy.allowed("https://ejemplo.org/privado/informe")


def test_se_aplica_el_grupo_especifico_de_nuestro_agente(respx_mock: respx.MockRouter) -> None:
    # Con un grupo para AtalayaBot, ese grupo sustituye al de "*" (estándar robots.txt).
    respx_mock.get("https://ejemplo.org/robots.txt").respond(200, text=ROBOTS)
    policy = _policy()

    assert not policy.allowed("https://ejemplo.org/solo-bots/x")
    assert policy.allowed("https://ejemplo.org/privado/informe")


def test_robots_se_descarga_una_vez_por_host(respx_mock: respx.MockRouter) -> None:
    route = respx_mock.get("https://ejemplo.org/robots.txt").respond(200, text=ROBOTS)
    policy = _policy()

    policy.allowed("https://ejemplo.org/a")
    policy.allowed("https://ejemplo.org/b")

    assert route.call_count == 1


@pytest.mark.parametrize("status", [404, 410])
def test_robots_inexistente_permite_todo(respx_mock: respx.MockRouter, status: int) -> None:
    respx_mock.get("https://ejemplo.org/robots.txt").respond(status)
    assert _policy().allowed("https://ejemplo.org/cualquier/cosa")


def test_error_de_red_al_leer_robots_hace_fallar_la_fuente(respx_mock: respx.MockRouter) -> None:
    respx_mock.get("https://ejemplo.org/robots.txt").mock(side_effect=httpx.ConnectError("x"))
    with pytest.raises(RobotsUnavailable):
        _policy().allowed("https://ejemplo.org/a")


def test_error_del_servidor_al_leer_robots_hace_fallar_la_fuente(
    respx_mock: respx.MockRouter,
) -> None:
    respx_mock.get("https://ejemplo.org/robots.txt").respond(503)
    with pytest.raises(RobotsUnavailable):
        _policy().allowed("https://ejemplo.org/a")


def test_robots_prohibido_para_nosotros_no_se_presupone_permiso(
    respx_mock: respx.MockRouter,
) -> None:
    respx_mock.get("https://ejemplo.org/robots.txt").respond(403)
    with pytest.raises(RobotsUnavailable):
        _policy().allowed("https://ejemplo.org/a")
