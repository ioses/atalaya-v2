"""Infraestructura común de tests (T014).

Los tests de integración usan un PostgreSQL real: crean la base `atalaya_test` en el mismo
servidor que `DATABASE_URL`, le aplican las migraciones Alembic reales y aíslan cada test en una
transacción que se revierte al terminar. Las fronteras externas (fuentes y API de Anthropic) se
simulan con `respx` y respuestas de `tests/fixtures/`.

Ejecución: `docker compose run --rm app pytest` (dentro de la red de Docker).
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import anthropic
import httpx2
import pytest
import respx
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from atalaya.config import Settings
from atalaya.db.session import get_session
from atalaya.main import create_app
from atalaya.web.security import CSRF_COOKIE

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures"
TEST_DATABASE = "atalaya_test"
LOCAL_BASE_URL = "http://127.0.0.1"


def _server_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        pytest.fail(
            "DATABASE_URL no está definida. Los tests de integración necesitan PostgreSQL: "
            "ejecútalos con `docker compose run --rm app pytest`."
        )
    return url


@pytest.fixture(scope="session")
def database_url() -> str:
    """Crea `atalaya_test` desde cero y le aplica las migraciones reales."""
    server = make_url(_server_url())
    admin = create_engine(server, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{TEST_DATABASE}" WITH (FORCE)'))
        conn.execute(text(f'CREATE DATABASE "{TEST_DATABASE}"'))
    admin.dispose()

    url = server.set(database=TEST_DATABASE).render_as_string(hide_password=False)
    alembic_cfg = Config(str(ROOT / "alembic.ini"))
    alembic_cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(alembic_cfg, "head")
    return url


@pytest.fixture(scope="session")
def engine(database_url: str) -> Iterator[Engine]:
    eng = create_engine(database_url)
    yield eng
    eng.dispose()


@pytest.fixture
def db_session(engine: Engine) -> Iterator[Session]:
    """Sesión dentro de una transacción que se revierte al terminar el test."""
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def settings(database_url: str, tmp_path: Path) -> Settings:
    """Configuración de test: sin umbrales calibrados y sin planificador en segundo plano."""
    return Settings(database_url=database_url, config_dir=tmp_path, atalaya_scheduler_enabled=False)


@pytest.fixture
def app(settings: Settings, db_session: Session) -> FastAPI:
    application = create_app(settings)

    def _session_override() -> Iterator[Session]:
        yield db_session

    application.dependency_overrides[get_session] = _session_override
    return application


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app, base_url=LOCAL_BASE_URL) as test_client:
        yield test_client


@pytest.fixture
def csrf_token(client: TestClient) -> str:
    """Obtiene el token CSRF que la app entrega en una cookie en cualquier respuesta."""
    client.get("/health")
    token = client.cookies.get(CSRF_COOKIE)
    assert token, "la app no entregó la cookie CSRF"
    return token


@pytest.fixture
def load_fixture() -> Callable[[str], Any]:
    """Carga un archivo de `tests/fixtures/`: JSON como objeto, el resto como texto."""

    def _load(name: str) -> Any:
        path = FIXTURES / name
        content = path.read_text(encoding="utf-8")
        return json.loads(content) if path.suffix == ".json" else content

    return _load


@pytest.fixture
def respx_mock() -> Iterator[respx.MockRouter]:
    """Intercepta todo el HTTP saliente de `httpx`; una petición no prevista hace fallar el test."""
    with respx.mock(assert_all_called=False, assert_all_mocked=True) as router:
        yield router


ANTHROPIC_CREDENTIAL_VARS = (
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "ANTHROPIC_PROFILE",
    "ANTHROPIC_FEDERATION_RULE_ID",
    "ANTHROPIC_ORGANIZATION_ID",
    "ANTHROPIC_IDENTITY_TOKEN",
    "ANTHROPIC_IDENTITY_TOKEN_FILE",
)


@pytest.fixture(autouse=True)
def _no_real_anthropic_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ningún test puede llamar a la API real ni usar credenciales reales.

    El Compose pasa el `.env` del analista al contenedor; aquí se retiran sus credenciales y la
    URL de la API apunta a un puerto local cerrado, de modo que una llamada no simulada falla
    en local en vez de salir a internet.
    """
    for name in ANTHROPIC_CREDENTIAL_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:9")


@dataclass
class AnthropicMock:
    """Simula la API de Anthropic en su frontera HTTP (el SDK usa `httpx2`)."""

    status: int = 200
    body: dict[str, Any] = field(default_factory=dict)
    connect_error: bool = False
    requests: list[httpx2.Request] = field(default_factory=list)
    # Si se fija, decide la respuesta de cada petición a partir de su cuerpo JSON.
    handler: Callable[[dict[str, Any]], dict[str, Any]] | None = None

    def respond(self, body: dict[str, Any], status: int = 200) -> None:
        self.body, self.status, self.connect_error = body, status, False
        self.handler = None

    def respond_with(self, handler: Callable[[dict[str, Any]], dict[str, Any]]) -> None:
        self.handler, self.status, self.connect_error = handler, 200, False

    def fail_to_connect(self) -> None:
        self.connect_error = True

    def last_json(self) -> dict[str, Any]:
        result: dict[str, Any] = json.loads(self.requests[-1].content)
        return result

    def _handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        if self.connect_error:
            raise httpx2.ConnectError("sin red", request=request)
        body = json.loads(request.content)
        if self.handler is not None:
            status, message = 200, self.handler(body)
        else:
            status, message = self.status, self.body
        if status == 200 and body.get("stream"):
            return httpx2.Response(
                200, content=_sse(message), headers={"content-type": "text/event-stream"}
            )
        return httpx2.Response(status, json=message)

    def client(self) -> anthropic.Anthropic:
        return anthropic.Anthropic(
            api_key="clave-de-test",
            base_url="https://api.anthropic.com",
            max_retries=0,
            http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(self._handle)),
        )


def _sse(message: dict[str, Any]) -> bytes:
    """El mismo mensaje como eventos de streaming de la API (el proveedor usa streaming)."""
    usage = message.get("usage", {})
    start = {
        **{k: v for k, v in message.items() if k not in ("content", "usage")},
        "content": [],
        "stop_reason": None,
        "stop_sequence": None,
        "usage": {"input_tokens": usage.get("input_tokens", 0), "output_tokens": 0},
    }
    events: list[dict[str, Any]] = [{"type": "message_start", "message": start}]
    for index, block in enumerate(message.get("content", [])):
        if block["type"] == "text":
            empty: dict[str, Any] = {"type": "text", "text": ""}
            delta: dict[str, Any] = {"type": "text_delta", "text": block["text"]}
        else:  # thinking
            empty = {"type": "thinking", "thinking": "", "signature": ""}
            delta = {"type": "thinking_delta", "thinking": block.get("thinking", "")}
        events += [
            {"type": "content_block_start", "index": index, "content_block": empty},
            {"type": "content_block_delta", "index": index, "delta": delta},
            {"type": "content_block_stop", "index": index},
        ]
    events += [
        {
            "type": "message_delta",
            "delta": {
                "stop_reason": message.get("stop_reason"),
                "stop_sequence": message.get("stop_sequence"),
            },
            "usage": {"output_tokens": usage.get("output_tokens", 0)},
        },
        {"type": "message_stop"},
    ]
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode()


@pytest.fixture
def anthropic_mock() -> AnthropicMock:
    return AnthropicMock()
