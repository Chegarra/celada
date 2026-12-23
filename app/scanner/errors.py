"""Errores del dominio del escáner.

Los mensajes están pensados para el usuario: explican qué regla falla, pero nunca
repiten la URL recibida ni dan detalles internos.
"""

from typing import Literal


class ScannerError(Exception):
    """Base común de los errores del escáner."""


class InvalidURLError(ScannerError):
    """La URL no cumple las reglas de formato. La API la traduce a un `422`."""


class DestinationNotAllowedError(ScannerError):
    """El destino no es público. La API la traduce a un `403`.

    El mensaje es fijo: no revela qué IP se ha encontrado ni por qué se rechaza.
    """

    def __init__(self) -> None:
        """Crea el error con su mensaje fijo."""
        super().__init__("Destino no permitido.")


class DNSResolutionError(ScannerError):
    """No se pudo resolver el dominio. La API la traduce a un `502`."""

    def __init__(self) -> None:
        """Crea el error con su mensaje fijo."""
        super().__init__("No se pudo resolver el dominio.")


class FetchTimeoutError(ScannerError):
    """Se agotó el tiempo de espera. La API la traduce a un `504`."""

    def __init__(self) -> None:
        """Crea el error con su mensaje fijo."""
        super().__init__("Tiempo agotado.")


class ConnectionFailedError(ScannerError):
    """No se pudo obtener una respuesta válida de la web. La API da un `502`."""

    def __init__(self) -> None:
        """Crea el error con su mensaje fijo."""
        super().__init__(
            "No se pudo conectar con la web, o su certificado TLS no es válido."
        )


class TooManyRedirectsError(ScannerError):
    """La web redirige más veces de las permitidas. La API la traduce a un `502`."""

    def __init__(self) -> None:
        """Crea el error con su mensaje fijo."""
        super().__init__("Demasiadas redirecciones.")


class AnalysisNotFoundError(ScannerError):
    """No existe el análisis pedido. La API la traduce a un `404`."""

    def __init__(self) -> None:
        """Crea el error con su mensaje fijo."""
        super().__init__("Análisis no encontrado.")


_RATE_LIMIT_REASONS = {
    "client": "Demasiados análisis desde tu conexión.",
    "target": "Se han hecho demasiados análisis de esta web.",
}


class RateLimitedError(ScannerError):
    """Se superó un límite de uso. La API la traduce a un `429` con `Retry-After`.

    El mensaje no incluye la IP del cliente ni el dominio, solo cuánto esperar.

    Attributes:
        scope: Qué límite se superó: `client` (por IP) o `target` (por dominio).
        retry_after: Segundos que hay que esperar, siempre al menos 1.
    """

    def __init__(self, scope: Literal["client", "target"], retry_after: int) -> None:
        """Crea el error con su mensaje fijo según el límite."""
        reason = _RATE_LIMIT_REASONS[scope]
        unit = "segundo" if retry_after == 1 else "segundos"
        super().__init__(f"{reason} Inténtalo de nuevo en {retry_after} {unit}.")
        self.scope = scope
        self.retry_after = retry_after
