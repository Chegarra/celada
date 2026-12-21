"""Fixtures comunes a todos los tests."""

import logging
from collections.abc import Iterator

import pytest
import structlog

# Loggers que modifica `configure_logging`.
CONFIGURED_LOGGERS = (
    "",
    "uvicorn",
    "uvicorn.error",
    "uvicorn.access",
    "httpcore",
    "httpx",
)


@pytest.fixture(autouse=True)
def restore_logging() -> Iterator[None]:
    """Deshace al terminar la configuración de logs que haga cada test."""
    saved = [
        (logger, logger.handlers[:], logger.level, logger.propagate)
        for logger in map(logging.getLogger, CONFIGURED_LOGGERS)
    ]
    yield
    for logger, handlers, level, propagate in saved:
        logger.handlers, logger.propagate = handlers, propagate
        logger.setLevel(level)
    structlog.reset_defaults()
    structlog.contextvars.clear_contextvars()
