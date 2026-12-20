"""T019: `GET /health` refleja el estado real de la base de datos."""

from fastapi.testclient import TestClient

from atalaya.config import Settings
from atalaya.main import create_app


def test_health_con_base_de_datos_responde_ok(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "db": "ok"}


def test_health_sin_base_de_datos_responde_503() -> None:
    # Puerto sin servidor: la conexión falla de verdad, sin simular el núcleo.
    unreachable = Settings(database_url="postgresql+psycopg://u:p@127.0.0.1:1/ninguna")
    with TestClient(create_app(unreachable), base_url="http://127.0.0.1") as client:
        response = client.get("/health")
    assert response.status_code == 503
    assert response.json() == {"status": "error", "db": "error"}
