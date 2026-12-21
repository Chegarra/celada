"""Logs estructurados en JSON, sin datos personales.

Los logs propios y los de las librerías pasan por la misma cadena, para que el
filtro de privacidad (especificación, sección 6.8) se aplique a todos.

El filtro reconoce las URLs dentro de cualquier texto, pero las IPs de clientes
y las cookies solo por el nombre del campo: no deben escribirse en el mensaje.
"""

import logging
import re
import sys
from typing import TextIO
from urllib.parse import urlsplit

import structlog
from structlog.typing import EventDict, Processor, WrappedLogger

from app.config import LogLevel

REDACTED = "[oculto]"

_SENSITIVE_KEYS = frozenset(
    {
        "client",
        "client-ip",
        "cookie",
        "cookies",
        "forwarded",
        "ip",
        "ip-cliente",
        "remote-addr",
        "set-cookie",
        "x-forwarded-for",
        "x-real-ip",
    }
)
_URL_KEYS = frozenset({"url", "url-final"})
_URL_PATTERN = re.compile(r"""\b[a-z][a-z0-9+.-]*://[^\s<>"]+""", re.IGNORECASE)


def sanitize_url(url: str) -> str:
    """Reduce una URL a esquema, dominio, puerto y ruta.

    Args:
        url: URL tal como llegó, posiblemente con credenciales, query o fragmento.

    Returns:
        La URL sin esas partes, u `[oculto]` si no se puede interpretar.
    """
    try:
        parts = urlsplit(url)
    except ValueError:
        return REDACTED
    host = parts.netloc.rpartition("@")[2]
    prefix = f"{parts.scheme}://" if parts.scheme else ""
    return f"{prefix}{host}{parts.path}"


def _normalize_key(key: object) -> str:
    if isinstance(key, bytes):
        key = key.decode("latin-1")
    return str(key).lower().replace("_", "-")


def _redact(key: str, value: object) -> object:
    """Limpia un valor según el nombre de su campo, recorriendo colecciones."""
    if key in _SENSITIVE_KEYS:
        return REDACTED
    if value is None or isinstance(value, bool | int | float):
        return value
    if isinstance(value, dict):
        return {str(k): _redact(_normalize_key(k), v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        # Las cabeceras HTTP suelen viajar como pares (nombre, valor).
        if len(value) == 2 and _normalize_key(value[0]) in _SENSITIVE_KEYS:
            return [str(value[0]), REDACTED]
        return [_redact(key, item) for item in value]
    # Cualquier otro objeto se convierte a texto aquí: si lo hiciera el
    # serializador JSON, se saltaría el filtro.
    text = str(value)
    if key in _URL_KEYS:
        return sanitize_url(text)
    return _URL_PATTERN.sub(lambda match: sanitize_url(match.group()), text)


def redact_sensitive_data(
    logger: WrappedLogger, method_name: str, event_dict: EventDict
) -> EventDict:
    """Procesador de structlog que aplica el filtro de privacidad a un evento."""
    return {key: _redact(_normalize_key(key), v) for key, v in event_dict.items()}


def configure_logging(level: LogLevel, stream: TextIO | None = None) -> None:
    """Configura structlog y `logging` para escribir una línea JSON por evento.

    Debe llamarse al crear la aplicación, después de que uvicorn haya puesto su
    propia configuración, que aquí se sustituye.

    Args:
        level: Nivel mínimo que se registra.
        stream: Destino de los logs; por defecto, la salida estándar.
    """
    shared: list[Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
    ]
    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            *shared,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
    )
    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=shared,
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            structlog.processors.StackInfoRenderer(),
            # La traza se convierte en texto antes de filtrar, para limpiarla.
            structlog.processors.format_exc_info,
            redact_sensitive_data,
            structlog.processors.JSONRenderer(ensure_ascii=False),
        ],
    )
    handler = logging.StreamHandler(stream or sys.stdout)
    handler.setFormatter(formatter)

    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level.upper())

    for name in ("uvicorn", "uvicorn.error"):
        library = logging.getLogger(name)
        library.handlers = []
        library.propagate = True

    # El log de accesos lleva la IP del cliente y la query dentro del mensaje.
    access = logging.getLogger("uvicorn.access")
    access.handlers = []
    access.propagate = False

    # En nivel debug, httpcore vuelca las cabeceras recibidas, cookies incluidas.
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    # httpx anota la URL de cada petición, con la IP de destino.
    logging.getLogger("httpx").setLevel(logging.WARNING)
