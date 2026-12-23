"""Ayudas para los tests que usan el PostgreSQL de desarrollo.

La base de datos se arranca con `docker-compose.dev.yml` (ADR 0013). Si no está
disponible, los tests fallan con un mensaje claro en lugar de saltarse: un CI
sin base de datos no debe dar la apariencia de estar en verde.
"""

from pydantic import Field, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.config import Settings

START_HINT = (
    "Falta la base de datos de desarrollo. Copia .env.example a .env y ejecuta: "
    "docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d db"
)


class OwnerCredentials(BaseSettings):
    """Contraseña del propietario, que solo existe en el entorno de desarrollo."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    password: SecretStr = Field(validation_alias="BD_CLAVE_PROPIETARIO")


def app_settings() -> Settings:
    """Configuración del usuario de la aplicación (`celada_app`).

    Raises:
        ValidationError: Si falta `BD_CLAVE` en el entorno y en `.env`.
    """
    return Settings()


def owner_settings() -> Settings:
    """Configuración del usuario propietario (`celada_owner`).

    Raises:
        ValidationError: Si falta `BD_CLAVE_PROPIETARIO` en el entorno y en `.env`.
    """
    credentials = OwnerCredentials()
    return Settings(
        BD_USUARIO="celada_owner",
        BD_CLAVE=credentials.password.get_secret_value(),
    )


def explain_missing_configuration(error: ValidationError) -> str:
    """Mensaje para quien ejecuta los tests sin haber preparado el entorno."""
    missing = ", ".join(str(item["loc"][0]) for item in error.errors())
    return f"Faltan variables ({missing}) en el entorno o en .env. {START_HINT}"


# Límites muy altos y caché apagada: no estorban a los tests que no los prueban.
RELAXED_LIMITS: dict[str, int] = {
    "ip_limit_per_minute": 1000,
    "target_limit_per_hour": 1000,
    "cache_seconds": 0,
}
