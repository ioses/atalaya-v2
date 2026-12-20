"""T021: idioma de la interfaz por cookie, con español por defecto."""

from fastapi.testclient import TestClient


def test_idioma_por_defecto_es_espanol(client: TestClient) -> None:
    response = client.get("/no-existe")
    assert response.status_code == 404
    assert '<html lang="es">' in response.text
    assert "Página no encontrada" in response.text


def test_cambiar_a_ingles_cambia_la_interfaz(client: TestClient, csrf_token: str) -> None:
    response = client.post(
        "/lang",
        data={"lang": "en", "csrf_token": csrf_token},
        headers={"Referer": "http://127.0.0.1/model-calls"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/model-calls"
    assert client.cookies.get("lang") == "en"

    page = client.get("/no-existe")
    assert '<html lang="en">' in page.text
    assert "Page not found" in page.text


def test_redireccion_solo_a_rutas_locales(client: TestClient, csrf_token: str) -> None:
    response = client.post(
        "/lang",
        data={"lang": "es", "csrf_token": csrf_token},
        headers={"Referer": "https://atacante.example/phishing"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/phishing"


def test_idioma_no_admitido_se_rechaza(client: TestClient, csrf_token: str) -> None:
    response = client.post("/lang", data={"lang": "fr", "csrf_token": csrf_token})
    assert response.status_code == 422
