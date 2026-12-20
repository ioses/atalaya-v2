"""T015: `atalaya serve` solo escucha en loopback fuera del contenedor (FR-037)."""

import pytest

from atalaya.cli import main
from atalaya.launcher import LauncherError, resolve_bind


def test_fuera_del_contenedor_por_defecto_escucha_en_loopback() -> None:
    assert resolve_bind(host=None, port=None, in_container=False, default_port=8765) == (
        "127.0.0.1",
        8765,
    )


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "::1"])
def test_fuera_del_contenedor_acepta_loopback(host: str) -> None:
    assert resolve_bind(host=host, port=9000, in_container=False, default_port=8000)[0] == host


@pytest.mark.parametrize("host", ["0.0.0.0", "192.168.1.40", "::"])
def test_fuera_del_contenedor_rechaza_direcciones_no_loopback(host: str) -> None:
    with pytest.raises(LauncherError):
        resolve_bind(host=host, port=None, in_container=False, default_port=8000)


def test_dentro_del_contenedor_escucha_en_todas_las_interfaces_del_contenedor() -> None:
    # El Compose publica el puerto solo en 127.0.0.1 del equipo.
    assert resolve_bind(host=None, port=None, in_container=True, default_port=8765) == (
        "0.0.0.0",
        8000,
    )


def test_cli_serve_con_host_no_loopback_termina_con_error(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@db:5432/atalaya")
    monkeypatch.delenv("ATALAYA_IN_CONTAINER", raising=False)

    exit_code = main(["serve", "--host", "0.0.0.0"])

    assert exit_code == 2
    assert "127.0.0.1" in capsys.readouterr().err
