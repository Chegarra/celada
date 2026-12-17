"""Configuración del servicio, leída de variables de entorno.

Los valores se validan al construir `Settings`: si alguno no es válido, el
servicio no arranca en lugar de fallar más tarde.
"""

from ipaddress import IPv4Network, IPv6Network
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from sqlalchemy import URL

LogLevel = Literal["debug", "info", "warning", "error"]


class Settings(BaseSettings):
    """Valores configurables de Celada.

    El entorno tiene prioridad sobre el archivo `.env`. Las variables que no
    corresponden a ningún campo se ignoran, porque `.env` lo comparten otros
    servicios de Docker Compose.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    retention_days: int = Field(90, ge=1, validation_alias="RETENCION_DIAS")
    auto_delete: bool = Field(True, validation_alias="BORRADO_AUTOMATICO")
    trusted_proxies: Annotated[tuple[IPv4Network | IPv6Network, ...], NoDecode] = Field(
        (), validation_alias="PROXIES_CONFIANZA"
    )
    ip_limit_per_minute: int = Field(10, ge=1, validation_alias="LIMITE_IP_POR_MINUTO")
    target_limit_per_hour: int = Field(
        10, ge=1, validation_alias="LIMITE_DESTINO_POR_HORA"
    )
    cache_seconds: int = Field(300, ge=0, validation_alias="CACHE_SEGUNDOS")
    log_level: LogLevel = Field("info", validation_alias="NIVEL_LOG")

    # Conexión a PostgreSQL con las credenciales del propio proceso: la app usa
    # `celada_app` y las migraciones, `celada_owner` (ADR 0001).
    db_host: str = Field("127.0.0.1", min_length=1, validation_alias="BD_HOST")
    db_port: int = Field(5432, ge=1, le=65535, validation_alias="BD_PUERTO")
    db_name: str = Field("celada", min_length=1, validation_alias="BD_NOMBRE")
    db_user: str = Field("celada_app", min_length=1, validation_alias="BD_USUARIO")
    db_password: SecretStr = Field(min_length=1, validation_alias="BD_CLAVE")

    @property
    def database_url(self) -> URL:
        """URL de conexión asíncrona, sin pasar por texto.

        `URL.create` escapa por sí sola los caracteres especiales de la
        contraseña, que en una cadena `postgresql://…` romperían la URL.
        """
        return URL.create(
            "postgresql+asyncpg",
            username=self.db_user,
            password=self.db_password.get_secret_value(),
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
        )

    @field_validator("trusted_proxies", mode="before")
    @classmethod
    def _split_proxies(cls, value: object) -> object:
        """Admite una lista separada por comas, más cómoda que JSON en `.env`."""
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @field_validator("log_level", mode="before")
    @classmethod
    def _lowercase_level(cls, value: object) -> object:
        return value.lower() if isinstance(value, str) else value
