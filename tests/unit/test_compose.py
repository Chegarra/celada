"""Vigila las medidas de seguridad de `docker-compose.yml`.

Son medidas del modelo de amenazas (especificación 6.10 y 9.1) que un cambio
aparentemente inocente podría deshacer sin que ningún otro test lo notara.
"""

from pathlib import Path
from typing import Any

import pytest
import yaml  # type: ignore[import-untyped]  # pyyaml no incluye tipos.

ROOT = Path(__file__).parents[2]
SERVICES = ["app", "migrate", "db"]


def load(name: str) -> dict[str, Any]:
    """Lee un archivo Compose (`Any`: es YAML arbitrario)."""
    loaded: dict[str, Any] = yaml.safe_load((ROOT / name).read_text(encoding="utf-8"))
    return loaded


def variable_names(service: dict[str, Any]) -> list[str]:
    """Nombres de las variables de entorno que recibe un servicio."""
    return [str(item).split("=")[0] for item in service["environment"]]


@pytest.fixture(scope="module")
def compose() -> dict[str, Any]:
    return load("docker-compose.yml")


def test_app_publishes_only_on_loopback(compose: dict[str, Any]) -> None:
    ports = compose["services"]["app"]["ports"]

    assert ports
    assert all(str(port).startswith("127.0.0.1:") for port in ports)


@pytest.mark.parametrize("service", ["migrate", "db"])
def test_internal_service_does_not_publish_or_expose_ports(
    compose: dict[str, Any], service: str
) -> None:
    definition = compose["services"][service]

    assert "ports" not in definition
    assert "expose" not in definition


@pytest.mark.parametrize("service", ["migrate", "db"])
def test_internal_service_is_only_on_an_internal_network(
    compose: dict[str, Any], service: str
) -> None:
    networks = compose["services"][service]["networks"]

    assert networks
    assert all(compose["networks"][name].get("internal") is True for name in networks)


@pytest.mark.parametrize("service", SERVICES)
def test_service_runs_without_capabilities_or_new_privileges(
    compose: dict[str, Any], service: str
) -> None:
    definition = compose["services"][service]

    assert definition["cap_drop"] == ["ALL"]
    assert "cap_add" not in definition
    assert "no-new-privileges:true" in definition["security_opt"]
    assert definition["read_only"] is True


def test_app_waits_for_a_healthy_database_and_finished_migrations(
    compose: dict[str, Any],
) -> None:
    dependencies = compose["services"]["app"]["depends_on"]

    assert dependencies["db"]["condition"] == "service_healthy"
    assert dependencies["migrate"]["condition"] == "service_completed_successfully"
    assert "healthcheck" in compose["services"]["db"]


def test_migrate_runs_once_and_is_not_restarted(compose: dict[str, Any]) -> None:
    migrate = compose["services"]["migrate"]

    assert migrate["command"] == ["alembic", "upgrade", "head"]
    assert migrate["restart"] == "no"
    assert migrate["depends_on"]["db"]["condition"] == "service_healthy"


def test_app_does_not_receive_owner_or_bootstrap_credentials(
    compose: dict[str, Any],
) -> None:
    app = compose["services"]["app"]

    forbidden = [
        name
        for name in variable_names(app)
        if name.startswith("POSTGRES_") or name == "BD_CLAVE_PROPIETARIO"
    ]

    assert "env_file" not in app
    assert not forbidden
    assert "BD_USUARIO=celada_app" in app["environment"]
    assert not any("BD_CLAVE_PROPIETARIO" in str(item) for item in app["environment"])


def test_migrate_connects_as_the_owner(compose: dict[str, Any]) -> None:
    environment = compose["services"]["migrate"]["environment"]

    assert "BD_USUARIO=celada_owner" in environment
    assert any(
        str(item).startswith("BD_CLAVE=${BD_CLAVE_PROPIETARIO") for item in environment
    )


def test_development_file_only_publishes_the_database_on_loopback() -> None:
    development = load("docker-compose.dev.yml")

    assert list(development["services"]) == ["db"]
    database = development["services"]["db"]
    assert database["ports"] == ["127.0.0.1:5432:5432"]
    assert database["networks"] == ["interna", "desarrollo"]


def test_development_network_gives_the_database_no_internet_access() -> None:
    development = load("docker-compose.dev.yml")

    options = development["networks"]["desarrollo"]["driver_opts"]

    assert options["com.docker.network.bridge.enable_ip_masquerade"] == "false"
    assert development["networks"]["desarrollo"].get("internal") is not False
