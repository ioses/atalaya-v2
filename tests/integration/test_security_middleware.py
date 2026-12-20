"""T017: comprobación de Host, CSRF y Origin (contracts/http-routes.md, "Reglas comunes")."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from atalaya.web.security import CSRF_HEADER


def _add_probe_route(app: FastAPI) -> None:
    """Ruta de escritura mínima, solo en el test, para probar las reglas comunes."""

    @app.post("/_prueba")
    def _probe() -> dict[str, str]:
        return {"ok": "sí"}


def test_host_no_local_se_rechaza(client: TestClient) -> None:
    response = client.get("/health", headers={"Host": "atacante.example"})
    assert response.status_code == 400


def test_host_local_con_puerto_se_acepta(client: TestClient) -> None:
    response = client.get("/health", headers={"Host": "localhost:8765"})
    assert response.status_code == 200


def test_post_sin_token_csrf_se_rechaza(app: FastAPI, client: TestClient) -> None:
    _add_probe_route(app)
    response = client.post("/_prueba")
    assert response.status_code == 403


def test_post_con_token_que_no_coincide_se_rechaza(
    app: FastAPI, client: TestClient, csrf_token: str
) -> None:
    _add_probe_route(app)
    response = client.post("/_prueba", headers={CSRF_HEADER: csrf_token + "x"})
    assert response.status_code == 403


def test_post_con_origin_ajeno_se_rechaza(
    app: FastAPI, client: TestClient, csrf_token: str
) -> None:
    _add_probe_route(app)
    response = client.post(
        "/_prueba", headers={CSRF_HEADER: csrf_token, "Origin": "https://atacante.example"}
    )
    assert response.status_code == 403


def test_post_con_token_en_cabecera_y_origin_local_se_acepta(
    app: FastAPI, client: TestClient, csrf_token: str
) -> None:
    _add_probe_route(app)
    response = client.post(
        "/_prueba", headers={CSRF_HEADER: csrf_token, "Origin": "http://127.0.0.1:8765"}
    )
    assert response.status_code == 200


def test_post_con_token_en_formulario_se_acepta(
    app: FastAPI, client: TestClient, csrf_token: str
) -> None:
    _add_probe_route(app)
    response = client.post("/_prueba", data={"csrf_token": csrf_token})
    assert response.status_code == 200
