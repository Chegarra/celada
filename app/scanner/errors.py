"""Errores del dominio del escáner.

Los mensajes están pensados para el usuario: explican qué regla falla, pero nunca
repiten la URL recibida ni dan detalles internos.
"""


class ScannerError(Exception):
    """Base común de los errores del escáner."""


class InvalidURLError(ScannerError):
    """La URL no cumple las reglas de formato. La API la traduce a un `422`."""
