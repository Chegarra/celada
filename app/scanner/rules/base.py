"""Interfaz común de las reglas y modelos de su resultado (especificación 5.6).

Cada comprobación es una regla independiente y **pura**: recibe lo observado en el
análisis y devuelve un resultado, sin red, base de datos ni estado.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol

from app.scanner.fetcher import HttpCheck


class Status(StrEnum):
    """Estado de una comprobación, con el texto que ve el usuario en el informe."""

    CORRECT = "correcto"
    IMPROVABLE = "mejorable"
    MISSING = "falta"
    RISK = "riesgo"
    INFORMATIVE = "informativo"


class Bonus(StrEnum):
    """Buenas prácticas que se reconocen sin sumar puntos (especificación 5.4)."""

    HSTS_PRELOAD = "hsts-preload"
    HOST_COOKIE_PREFIX = "cookies-host-prefix"
    COOP_SAME_ORIGIN = "coop-same-origin"


@dataclass(frozen=True)
class RuleContext:
    """Lo que las reglas pueden mirar de un análisis.

    Attributes:
        headers: Cabeceras de la respuesta final, como pares (nombre, valor).
        https: Si la URL final es `https://`.
        http_check: Qué hace la versión `http://` de la web.
    """

    headers: tuple[tuple[str, str], ...]
    https: bool
    http_check: HttpCheck

    def values(self, name: str) -> tuple[str, ...]:
        """Todos los valores de una cabecera, en orden y sin mirar mayúsculas."""
        wanted = name.lower()
        return tuple(value for key, value in self.headers if key.lower() == wanted)


@dataclass(frozen=True)
class RuleResult:
    """Resultado de una comprobación.

    Attributes:
        check: Identificador, por ejemplo `strict-transport-security`.
        status: Cómo ha quedado.
        value: Lo que envió el servidor, o `None` si no envió nada.
        points: Puntos que resta (0 si está bien).
        explanation: Qué hace esta protección, en una o dos frases.
        recommendation: Cómo corregirlo, con un ejemplo del valor recomendado.
        reference: Enlace a MDN u OWASP.
        bonuses: Buenas prácticas adicionales detectadas por la regla.
        limitations: Avisos sobre lo que la regla no puede ver.
        fixes: Configuración que lo corrige, por servidor. La añade el servicio.
    """

    check: str
    status: Status
    value: str | None
    points: int
    explanation: str
    recommendation: str
    reference: str
    bonuses: tuple[Bonus, ...] = ()
    limitations: tuple[str, ...] = ()
    fixes: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """Impide que una regla sume puntos: la escala es de 0 a 100."""
        if self.points < 0:
            raise ValueError("Los puntos restados no pueden ser negativos.")


class Rule(Protocol):
    """Una comprobación. Siempre devuelve un resultado, aunque no le aplique."""

    def evaluate(self, context: RuleContext) -> RuleResult:
        """Evalúa la comprobación sobre lo observado en el análisis."""
        ...
