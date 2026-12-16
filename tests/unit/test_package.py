"""Comprobación mínima de que el paquete de la aplicación está disponible."""

import importlib


def test_app_package_is_importable() -> None:
    package = importlib.import_module("app")

    assert package.__doc__
