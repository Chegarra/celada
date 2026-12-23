"""Límite de peticiones y caché de informes, en memoria (especificación 6.3).

Todo es de un solo proceso y se pierde al reiniciar; no se guarda nada en disco.
Ninguna estructura crece sin límite: las tablas tienen un tamaño máximo.
"""

import hashlib
import math
import time
from collections import deque
from collections.abc import Callable

from app.scanner.report import AnalysisReport


def cache_key(url: str) -> str:
    """Clave de caché de una URL normalizada y completa, con su *query*.

    Es un hash: la *query* puede llevar tokens y no debe quedar en ningún sitio
    (especificación 6.8), pero dos URLs con distinta *query* no deben compartir
    informe.
    """
    return hashlib.sha256(url.encode()).hexdigest()


class SlidingWindowLimiter:
    """Deja pasar como mucho `limit` peticiones por clave en una ventana móvil.

    Una petición deja de contar justo cuando cumple `window_seconds`. Las
    rechazadas no se anotan, para que insistir no alargue el bloqueo.
    """

    def __init__(
        self,
        limit: int,
        window_seconds: float,
        clock: Callable[[], float] = time.monotonic,
        max_keys: int = 10_000,
    ) -> None:
        """Crea el limitador.

        Args:
            limit: Peticiones permitidas por clave y ventana (al menos 1).
            window_seconds: Duración de la ventana.
            clock: Reloj monótono en segundos. Solo se sustituye en tests.
            max_keys: Claves que se recuerdan a la vez.

        Raises:
            ValueError: Si `limit` es menor que 1.
        """
        if limit < 1:
            raise ValueError("El límite debe ser al menos 1.")
        self._limit = limit
        self._window = window_seconds
        self._clock = clock
        self._max_keys = max_keys
        self._hits: dict[str, deque[float]] = {}

    def __len__(self) -> int:
        """Cuántas claves se recuerdan ahora."""
        return len(self._hits)

    def hit(self, key: str) -> int | None:
        """Anota una petición si cabe.

        Args:
            key: Quién hace la petición (IP o dominio).

        Returns:
            `None` si pasa, o los segundos (al menos 1) hasta que haya un hueco.
        """
        now = self._clock()
        hits = self._hits.get(key)
        if hits is None:
            self._make_room(now)
            hits = self._hits[key] = deque()
        while hits and now - hits[0] >= self._window:
            hits.popleft()
        if len(hits) >= self._limit:
            # Las peticiones que cumplen la ventana ya se han descartado: queda > 0.
            return math.ceil(hits[0] + self._window - now)
        hits.append(now)
        return None

    def _make_room(self, now: float) -> None:
        """Libera sitio para una clave nueva si la tabla está llena."""
        if len(self._hits) < self._max_keys:
            return
        expired = [
            key
            for key, hits in self._hits.items()
            if not hits or now - hits[-1] >= self._window
        ]
        for key in expired:
            del self._hits[key]
        if len(self._hits) >= self._max_keys:
            del self._hits[next(iter(self._hits))]


class ReportCache:
    """Informes recientes por clave, con caducidad y tamaño máximo."""

    def __init__(
        self,
        ttl_seconds: float,
        clock: Callable[[], float] = time.monotonic,
        max_entries: int = 256,
    ) -> None:
        """Crea la caché.

        Args:
            ttl_seconds: Cuánto vive un informe; 0 la desactiva.
            clock: Reloj monótono en segundos. Solo se sustituye en tests.
            max_entries: Informes que se guardan a la vez.
        """
        self._ttl = ttl_seconds
        self._clock = clock
        self._max_entries = max_entries
        self._entries: dict[str, tuple[float, AnalysisReport]] = {}

    def __len__(self) -> int:
        """Cuántos informes hay guardados, caducados o no."""
        return len(self._entries)

    def get(self, key: str) -> AnalysisReport | None:
        """Devuelve el informe de la clave si no ha caducado."""
        entry = self._entries.get(key)
        if entry is None:
            return None
        expires_at, report = entry
        if self._clock() >= expires_at:
            del self._entries[key]
            return None
        return report

    def put(self, key: str, report: AnalysisReport) -> None:
        """Guarda un informe durante `ttl_seconds`."""
        if self._ttl <= 0:
            return
        now = self._clock()
        self._entries.pop(key, None)
        if len(self._entries) >= self._max_entries:
            self._entries = {k: v for k, v in self._entries.items() if now < v[0]}
        if len(self._entries) >= self._max_entries:
            del self._entries[next(iter(self._entries))]
        self._entries[key] = (now + self._ttl, report)
