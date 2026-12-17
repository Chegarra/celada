"""Vigila las medidas de seguridad de `docker-compose.yml`.

Son medidas del modelo de amenazas (especificación 6.10 y 9.1) que un cambio
aparentemente inocente podría deshacer sin que ningún otro test lo notara.
"""

from pathlib import Path
from typing import Any

import pytest
import yaml  # type: ignore[import-untyped]  # pyyaml no incluye tipos.

COMPOSE = Path(__file__).parents[2] / "docker-compose.yml"


@pytest.fixture(scope="module")
def compose() -> dict[str, Any]:
    """Contenido del archivo (`Any`: es YAML arbitrario)."""
    loaded: dict[str, Any] = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))
    return loaded


def test_app_publishes_only_on_loopback(compose: dict[str, Any]) -> None:
    ports = compose["services"]["app"]["ports"]

    assert ports
    assert all(str(port).startswith("127.0.0.1:") for port in ports)


def test_database_does_not_publish_or_expose_ports(compose: dict[str, Any]) -> None:
    database = compose["services"]["db"]

    assert "ports" not in database
    assert "expose" not in database


def test_database_is_only_on_an_internal_network(compose: dict[str, Any]) -> None:
    networks = compose["services"]["db"]["networks"]

    assert networks
    assert all(compose["networks"][name].get("internal") is True for name in networks)


@pytest.mark.parametrize("service", ["app", "db"])
def test_service_runs_without_capabilities_or_new_privileges(
    compose: dict[str, Any], service: str
) -> None:
    definition = compose["services"][service]

    assert definition["cap_drop"] == ["ALL"]
    assert "cap_add" not in definition
    assert "no-new-privileges:true" in definition["security_opt"]
    assert definition["read_only"] is True


def test_app_waits_for_a_healthy_database(compose: dict[str, Any]) -> None:
    dependency = compose["services"]["app"]["depends_on"]["db"]

    assert dependency["condition"] == "service_healthy"
    assert "healthcheck" in compose["services"]["db"]


def test_app_does_not_receive_database_credentials(compose: dict[str, Any]) -> None:
    app = compose["services"]["app"]

    variables = [str(item).split("=")[0] for item in app["environment"]]

    assert "env_file" not in app
    assert not [name for name in variables if name.startswith("POSTGRES_")]
