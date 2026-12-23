"""Utilidades de los tests con TLS: una CA de prueba y un servidor HTTPS local.

Los certificados se crean con el comando `openssl` al ejecutar los tests y viven
en una carpeta temporal: nada de claves ni certificados en el repositorio.
"""

import asyncio
import contextlib
import shutil
import socket
import ssl
import subprocess
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path

import pytest

OPENSSL = shutil.which("openssl")

# Dominio que los tests tratan como público; el resolutor falso lo lleva a 127.0.0.1.
PUBLIC_DOMAIN = "ejemplo.test"


def closed_port() -> int:
    """Puerto de `127.0.0.1` en el que no escucha nadie."""
    with contextlib.closing(socket.socket()) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def run_openssl(*args: str | Path) -> None:
    """Ejecuta `openssl` con argumentos fijos; falla con un mensaje claro si falta."""
    if OPENSSL is None:
        pytest.fail(
            "Hace falta el comando openssl para crear los certificados de prueba."
        )
    # Los argumentos los escribe el propio test, nunca vienen de una entrada externa.
    subprocess.run([OPENSSL, *map(str, args)], check=True, capture_output=True)  # noqa: S603


@dataclass(frozen=True)
class CertificateAuthority:
    """Autoridad de certificación de prueba que firma certificados de servidor."""

    directory: Path

    @property
    def certificate(self) -> Path:
        """Ruta del certificado de la CA, el que debe confiar el cliente."""
        return self.directory / "ca.pem"

    @property
    def key(self) -> Path:
        """Ruta de la clave privada de la CA."""
        return self.directory / "ca.key"

    @classmethod
    def create(cls, directory: Path) -> CertificateAuthority:
        """Crea una CA autofirmada, válida un día, dentro de `directory`."""
        directory.mkdir(parents=True, exist_ok=True)
        authority = cls(directory)
        run_openssl(
            "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1",
            "-nodes", "-keyout", authority.key, "-out", authority.certificate,
            "-subj", "/CN=Celada CA de pruebas", "-days", "1",
            "-addext", "basicConstraints=critical,CA:TRUE",
            "-addext", "keyUsage=critical,keyCertSign",
            "-addext", "subjectKeyIdentifier=hash",
        )  # fmt: skip
        return authority

    def issue(self, name: str) -> tuple[Path, Path]:
        """Emite un certificado de servidor válido solo para el dominio `name`.

        Returns:
            La ruta del certificado y la de su clave privada.
        """
        key = self.directory / f"{name}.key"
        request = self.directory / f"{name}.csr"
        certificate = self.directory / f"{name}.pem"
        extensions = self.directory / f"{name}.ext"
        extensions.write_text(
            f"subjectAltName=DNS:{name}\n"
            "basicConstraints=critical,CA:FALSE\n"
            "extendedKeyUsage=serverAuth\n"
            "subjectKeyIdentifier=hash\n"
            "authorityKeyIdentifier=keyid\n"
        )
        run_openssl(
            "req", "-new", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1",
            "-nodes", "-keyout", key, "-out", request, "-subj", f"/CN={name}",
        )  # fmt: skip
        run_openssl(
            "x509", "-req", "-in", request, "-CA", self.certificate, "-CAkey", self.key,
            "-CAcreateserial", "-out", certificate, "-days", "1",
            "-extfile", extensions,
        )  # fmt: skip
        return certificate, key


@dataclass
class LocalServer:
    """Lo que ha visto un servidor local: puerto, SNI, peticiones y cabeceras `Host`."""

    port: int = 0
    seen_sni: list[str | None] = field(default_factory=list)
    seen_hosts: list[str | None] = field(default_factory=list)
    requests: list[bytes] = field(default_factory=list)


# Lo que responde el servidor: unos bytes tal cual, o una función que escribe a su aire.
type Response = bytes | Callable[[asyncio.StreamWriter], Awaitable[None]]

NO_CONTENT = b"HTTP/1.1 204 No Content\r\nConnection: close\r\n\r\n"


@asynccontextmanager
async def serve(
    response: Response = NO_CONTENT,
    *,
    certificate: Path | None = None,
    key: Path | None = None,
    host: str = "127.0.0.1",
    port: int = 0,
) -> AsyncIterator[LocalServer]:
    """Arranca un servidor local que responde lo mismo a todas las peticiones.

    Sin certificado habla HTTP; con él, HTTPS. Anota el nombre SNI de cada conexión,
    cada petición y su cabecera `Host`.
    """
    state = LocalServer()
    context = None
    if certificate is not None:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(certificate, key)

        def record_sni(
            _connection: ssl.SSLObject,
            server_name: str | None,
            _context: ssl.SSLContext,
        ) -> None:
            state.seen_sni.append(server_name)

        context.sni_callback = record_sni

    async def handle(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        # El cliente puede cortar en cualquier momento: es parte de las pruebas.
        with contextlib.suppress(OSError, asyncio.IncompleteReadError):
            head = await reader.readuntil(b"\r\n\r\n")
            state.requests.append(head)
            state.seen_hosts.append(
                next(
                    (
                        line.split(b":", 1)[1].strip().decode()
                        for line in head.split(b"\r\n")[1:]
                        if line.lower().startswith(b"host:")
                    ),
                    None,
                )
            )
            if isinstance(response, bytes):
                writer.write(response)
                await writer.drain()
            else:
                await response(writer)
        writer.close()
        with contextlib.suppress(OSError):
            await writer.wait_closed()

    server = await asyncio.start_server(handle, host, port, ssl=context)
    state.port = server.sockets[0].getsockname()[1]
    async with server:
        yield state


@asynccontextmanager
async def serve_tls(certificate: Path, key: Path) -> AsyncIterator[LocalServer]:
    """Servidor HTTPS en `127.0.0.1` que responde `204` a todo."""
    async with serve(certificate=certificate, key=key) as state:
        yield state
