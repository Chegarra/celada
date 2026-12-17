"""Tests de la configuración: valores por defecto, entorno y validación."""

from ipaddress import ip_network
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import make_url

from app.config import Settings

ENV_EXAMPLE = Path(__file__).parents[2] / ".env.example"
PASSWORD = "clave-de-prueba"  # noqa: S105 - contraseña ficticia de los tests
VARIABLES = {str(field.validation_alias) for field in Settings.model_fields.values()}


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Evita que las variables del equipo cambien el resultado de los tests."""
    for variable in VARIABLES:
        monkeypatch.delenv(variable, raising=False)


def test_settings_without_environment_uses_specification_defaults() -> None:
    settings = Settings(_env_file=None, BD_CLAVE=PASSWORD)

    assert settings.retention_days == 90
    assert settings.auto_delete is True
    assert settings.trusted_proxies == ()
    assert settings.ip_limit_per_minute == 10
    assert settings.target_limit_per_hour == 10
    assert settings.cache_seconds == 300
    assert settings.log_level == "info"
    assert settings.database_url.host == "127.0.0.1"
    assert settings.database_url.port == 5432
    assert settings.database_url.database == "celada"
    assert settings.database_url.username == "celada_app"


def test_settings_with_environment_variables_reads_them(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("RETENCION_DIAS", "30")
    monkeypatch.setenv("BORRADO_AUTOMATICO", "false")
    monkeypatch.setenv("PROXIES_CONFIANZA", "10.0.0.1, fd00::/8")
    monkeypatch.setenv("NIVEL_LOG", "WARNING")

    settings = Settings(_env_file=None, BD_CLAVE=PASSWORD)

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
        ("BD_PUERTO", "0"),
        ("BD_HOST", ""),
    ],
)
def test_settings_with_invalid_value_raises_validation_error(
    monkeypatch: pytest.MonkeyPatch, variable: str, value: str
) -> None:
    monkeypatch.setenv(variable, value)

    with pytest.raises(ValidationError):
        Settings(_env_file=None, BD_CLAVE=PASSWORD)


def test_settings_without_database_password_raises_validation_error() -> None:
    with pytest.raises(ValidationError, match="BD_CLAVE"):
        Settings(_env_file=None)


def test_settings_with_empty_database_password_raises_validation_error() -> None:
    with pytest.raises(ValidationError, match="BD_CLAVE"):
        Settings(_env_file=None, BD_CLAVE="")


def test_database_url_with_special_characters_in_password_keeps_it_intact() -> None:
    password = "p@ss:w/ord#?%"  # noqa: S105 - contraseña ficticia, con símbolos

    url = Settings(_env_file=None, BD_CLAVE=password).database_url

    reparsed = make_url(url.render_as_string(hide_password=False))
    assert reparsed.password == password
    assert reparsed.host == "127.0.0.1"


def test_database_password_is_not_shown_in_the_settings_representation() -> None:
    settings = Settings(_env_file=None, BD_CLAVE=PASSWORD)

    assert PASSWORD not in repr(settings)
    assert PASSWORD not in str(settings.model_dump())


def test_env_example_lists_every_settings_variable_and_only_compose_extras() -> None:
    lines = ENV_EXAMPLE.read_text(encoding="utf-8").splitlines()

    documented = {line.split("=")[0] for line in lines if line and line[0] != "#"}

    # Estas variables son solo de Docker Compose, no de `Settings`.
    compose_only = {"BD_CLAVE_PROPIETARIO"}
    extras = {
        name
        for name in documented - VARIABLES
        if name.startswith("POSTGRES_") or name in compose_only
    }
    assert documented - extras == VARIABLES


def test_env_example_values_are_valid() -> None:
    settings = Settings(_env_file=ENV_EXAMPLE)

    password = settings.db_password.get_secret_value()
    assert settings == Settings(_env_file=None, BD_CLAVE=password)
