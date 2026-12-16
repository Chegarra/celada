"""Comprueba que las protecciones del entorno de tests están activas."""

import asyncio
import socket

import pytest
from pytest_socket import SocketBlockedError


# El aviso de pytest-socket es el comportamiento esperado en este test.
@pytest.mark.filterwarnings("ignore:A test tried to use")
def test_network_socket_in_tests_is_blocked() -> None:
    with pytest.raises(SocketBlockedError):
        socket.socket(socket.AF_INET, socket.SOCK_STREAM)


@pytest.mark.asyncio
async def test_async_test_with_marker_runs_inside_event_loop() -> None:
    await asyncio.sleep(0)

    assert asyncio.get_running_loop().is_running()
