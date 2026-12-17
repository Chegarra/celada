"""Tests de la configuración: valores por defecto, entorno y validación."""

from ipaddress import ip_network
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import Settings

ENV_EXAMPLE = Path(__file__).parents[2] / ".env.example"
VARIABLES = {str(field.validation_alias) for field in Settings.model_fields.values()}


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Evita que las variables del equipo cambien el resultado de los tests."""
    for variable in VARIABLES:
        monkeypatch.delenv(variable, raising=False)


def test_settings_without_environment_uses_specification_defaults() -> None:
    settings = Settings(_env_file=None)

    assert settings.retention_days == 90
    assert settings.auto_delete is True
    assert settings.trusted_proxies == ()
    assert settings.ip_limit_per_minute == 10
    assert settings.target_limit_per_hour == 10
    assert settings.cache_seconds == 300
    assert settings.log_level == "info"


def test_settings_with_environment_variables_reads_them(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("RETENCION_DIAS", "30")
    monkeypatch.setenv("BORRADO_AUTOMATICO", "false")
    monkeypatch.setenv("PROXIES_CONFIANZA", "10.0.0.1, fd00::/8")
    monkeypatch.setenv("NIVEL_LOG", "WARNING")

    settings = Settings(_env_file=None)

    assert settings.retention_days == 30
    assert settings.auto_delete is False
    assert settings.trusted_proxies == (
        ip_network("10.0.0.1/32"),
        ip_network("fd00::/8"),
    )
    assert settings.log_level == "warning"


@pytest.mark.parametrize(
    ("variable", "value"),
    [
        ("RETENCION_DIAS", "0"),
        ("BORRADO_AUTOMATICO", "quizá"),
        ("PROXIES_CONFIANZA", "mi-proxy"),
        ("LIMITE_IP_POR_MINUTO", "0"),
        ("LIMITE_DESTINO_POR_HORA", "-1"),
        ("CACHE_SEGUNDOS", "cinco"),
        ("NIVEL_LOG", "todo"),
    ],
)
def test_settings_with_invalid_value_raises_validation_error(
    monkeypatch: pytest.MonkeyPatch, variable: str, value: str
) -> None:
    monkeypatch.setenv(variable, value)

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_env_example_lists_every_settings_variable_and_only_postgres_extras() -> None:
    lines = ENV_EXAMPLE.read_text(encoding="utf-8").splitlines()

    documented = {line.split("=")[0] for line in lines if line and line[0] != "#"}

    # Las POSTGRES_* son de Docker Compose, no de `Settings`.
    extras = {name for name in documented - VARIABLES if name.startswith("POSTGRES_")}
    assert documented - extras == VARIABLES


def test_env_example_values_are_valid() -> None:
    settings = Settings(_env_file=ENV_EXAMPLE)

    assert settings == Settings(_env_file=None)
