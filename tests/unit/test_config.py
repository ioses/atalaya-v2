"""T011: configuración por propósito y umbrales sin valores por defecto."""

from pathlib import Path

import pytest

from atalaya.config import Purpose, Settings, load_thresholds

DB = "postgresql+psycopg://u:p@db:5432/atalaya"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in [
        "ATALAYA_LLM_MODEL_SIGNALS",
        "ATALAYA_LLM_MODEL_DRIVERS",
        "ATALAYA_LLM_MODEL_SCENARIOS",
        "ATALAYA_LLM_MODEL_REPORT",
        "ATALAYA_LLM_EFFORT_SIGNALS",
        "ATALAYA_LLM_EFFORT_DRIVERS",
        "ATALAYA_LLM_EFFORT_SCENARIOS",
        "ATALAYA_LLM_EFFORT_REPORT",
        "ATALAYA_LLM_MAX_TOKENS_REPORT",
    ]:
        monkeypatch.delenv(name, raising=False)


def test_modelos_y_esfuerzo_por_defecto_por_proposito() -> None:
    settings = Settings(database_url=DB)

    assert settings.model_for(Purpose.SIGNALS).model == "claude-sonnet-5-5"
    for purpose in (Purpose.DRIVERS, Purpose.SCENARIOS, Purpose.REPORT):
        assert settings.model_for(purpose).model == "claude-opus-5-5"
    for purpose in Purpose:
        assert settings.model_for(purpose).effort == "medium"


def test_variables_de_entorno_sobrescriben_modelo_y_esfuerzo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ATALAYA_LLM_MODEL_REPORT", "claude-sonnet-5-5")
    monkeypatch.setenv("ATALAYA_LLM_EFFORT_SIGNALS", "low")

    settings = Settings(database_url=DB)

    assert settings.model_for(Purpose.REPORT).model == "claude-sonnet-5-5"
    assert settings.model_for(Purpose.SIGNALS).effort == "low"


def test_esfuerzo_no_valido_se_rechaza(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ATALAYA_LLM_EFFORT_DRIVERS", "altisimo")
    with pytest.raises(ValueError):
        Settings(database_url=DB)


def test_umbrales_sin_archivo_estan_sin_calibrar(tmp_path: Path) -> None:
    assert load_thresholds(tmp_path / "thresholds.toml") is None


def test_umbrales_incompletos_estan_sin_calibrar(tmp_path: Path) -> None:
    path = tmp_path / "thresholds.toml"
    path.write_text("same_fact = 0.8\n", encoding="utf-8")
    assert load_thresholds(path) is None


def test_umbrales_completos_se_cargan(tmp_path: Path) -> None:
    path = tmp_path / "thresholds.toml"
    path.write_text(
        'same_fact = 0.81\nsame_fact_window_days = 12\nstatus = "provisional"\npositives = 6\n',
        encoding="utf-8",
    )
    thresholds = load_thresholds(path)
    assert thresholds is not None
    assert thresholds.same_fact == 0.81
    assert thresholds.same_fact_window_days == 12
    assert thresholds.provisional and thresholds.positives == 6


def test_compare_documents_usa_el_modelo_y_el_esfuerzo_de_senales(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ATALAYA_LLM_MODEL_SIGNALS", "claude-haiku-5-5")
    monkeypatch.setenv("ATALAYA_LLM_EFFORT_SIGNALS", "low")
    settings = Settings(database_url=DB)
    assert settings.model_for(Purpose.COMPARE) == settings.model_for(Purpose.SIGNALS)


def test_limite_de_salida_por_proposito(monkeypatch: pytest.MonkeyPatch) -> None:
    """El informe tiene su propio límite de salida (32 000 por defecto, configurable); los demás
    propósitos mantienen 16 000."""
    settings = Settings(database_url=DB)
    assert settings.model_for(Purpose.REPORT).max_tokens == 32000
    for purpose in (Purpose.SIGNALS, Purpose.COMPARE, Purpose.DRIVERS, Purpose.SCENARIOS):
        assert settings.model_for(purpose).max_tokens == 16000

    monkeypatch.setenv("ATALAYA_LLM_MAX_TOKENS_REPORT", "24000")
    settings = Settings(database_url=DB)
    assert settings.model_for(Purpose.REPORT).max_tokens == 24000
    assert settings.model_for(Purpose.SCENARIOS).max_tokens == 16000


def test_traduccion_de_escenarios_con_sonnet(monkeypatch: pytest.MonkeyPatch) -> None:
    """El propósito translate_scenarios usa Sonnet por defecto y es configurable."""
    monkeypatch.delenv("ATALAYA_LLM_MODEL_TRANSLATE", raising=False)
    monkeypatch.delenv("ATALAYA_LLM_EFFORT_TRANSLATE", raising=False)
    choice = Settings(database_url=DB).model_for(Purpose.TRANSLATE)
    assert Purpose.TRANSLATE.value == "translate_scenarios"
    assert (choice.model, choice.effort, choice.max_tokens) == (
        "claude-sonnet-5-5",
        "medium",
        16000,
    )
    monkeypatch.setenv("ATALAYA_LLM_MODEL_TRANSLATE", "claude-opus-5-5")
    assert Settings(database_url=DB).model_for(Purpose.TRANSLATE).model == "claude-opus-5-5"


def test_limite_de_salida_de_la_traduccion(monkeypatch: pytest.MonkeyPatch) -> None:
    """Configurable para poder acotar el coste de una traducción (16 000 por defecto)."""
    monkeypatch.delenv("ATALAYA_LLM_MAX_TOKENS_TRANSLATE", raising=False)
    assert Settings(database_url=DB).model_for(Purpose.TRANSLATE).max_tokens == 16000
    monkeypatch.setenv("ATALAYA_LLM_MAX_TOKENS_TRANSLATE", "12000")
    assert Settings(database_url=DB).model_for(Purpose.TRANSLATE).max_tokens == 12000
