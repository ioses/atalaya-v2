"""T030: con el Compose levantado, la app solo responde en 127.0.0.1 (FR-037, SC-009).

Se ejecuta en el equipo anfitrión, no dentro del contenedor:
`uv run pytest -m smoke tests/smoke` (con `ATALAYA_PORT` si no es 8000).
"""

import os
import socket

import httpx
import pytest

pytestmark = pytest.mark.smoke

PORT = int(os.environ.get("ATALAYA_PORT", "8000"))


def _non_loopback_ipv4() -> list[str]:
    addresses = {
        info[4][0] for info in socket.getaddrinfo(socket.gethostname(), None, family=socket.AF_INET)
    }
    return sorted(a for a in addresses if not a.startswith("127.") and not a.startswith("169.254."))


def test_responde_en_loopback() -> None:
    response = httpx.get(f"http://127.0.0.1:{PORT}/health", timeout=5)
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "db": "ok"}


def test_rechaza_conexiones_desde_otras_interfaces() -> None:
    addresses = _non_loopback_ipv4()
    if not addresses:
        pytest.skip("el equipo no tiene ninguna dirección IPv4 fuera de loopback")
    for address in addresses:
        with pytest.raises(httpx.ConnectError):
            httpx.get(f"http://{address}:{PORT}/health", timeout=5)
