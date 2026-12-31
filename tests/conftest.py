import socket
import sys
from typing import NoReturn

import httpx
import psycopg
import pytest
from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlalchemy.engine.interfaces import Dialect


def block_network(*args: object, **kwargs: object) -> NoReturn:
    raise AssertionError("Network access is disabled in tests. Mock the external request.")


async def block_async_http(*args: object, **kwargs: object) -> NoReturn:
    block_network()


def block_postgresql(*args: object, **kwargs: object) -> NoReturn:
    raise AssertionError("PostgreSQL access is disabled in tests. Use in-memory SQLite.")


def require_memory_sqlite(
    dialect: Dialect, _connection_record: object, args: list[object], kwargs: dict[str, object]
) -> None:
    if dialect.name != "sqlite" or args != [":memory:"] or kwargs.get("uri"):
        raise AssertionError("Automated tests may only connect to in-memory SQLite.")


def pytest_configure(config: pytest.Config) -> None:
    # Fixtures run after collection. Set these before test modules import the app.
    patch = pytest.MonkeyPatch()
    config.add_cleanup(patch.undo)
    patch.setenv("PYTHON_DOTENV_DISABLED", "1")
    patch.setenv("APP_ENV", "development")
    patch.delenv("APP_API_KEY", raising=False)
    patch.setenv("DATABASE_URL", "sqlite:///:memory:")
    patch.setenv("API_FOOTBALL_KEY", "")
    patch.setenv("API_FOOTBALL_BASE_URL", "https://example.invalid")

    # Block HTTPX network transports without affecting MockTransport or TestClient.
    patch.setattr(httpx.HTTPTransport, "handle_request", block_network)
    patch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", block_async_http)

    # Windows Proactor uses CPython's TCP socketpair for its wakeup pipe.
    # Only the stdlib helper itself may connect to its loopback listener.
    # Never unpatch connect process-wide, even briefly (TestClient uses threads).
    original_connect = socket.socket.connect
    pair = getattr(socket, "_fallback_socketpair", socket.socketpair)

    def guarded_connect(sock: socket.socket, address: object) -> None:
        if (
            sys._getframe(1).f_code is pair.__code__
            and isinstance(address, tuple)
            and address[0] in ("127.0.0.1", "::1")
        ):
            return original_connect(sock, address)
        block_network()

    patch.setattr(socket.socket, "connect", guarded_connect)
    for name in ("connect_ex", "sendto"):
        patch.setattr(socket.socket, name, block_network)
    for name in ("getaddrinfo", "gethostbyname", "gethostbyname_ex", "gethostbyaddr", "getnameinfo"):
        patch.setattr(socket, name, block_network)

    # Block public Psycopg connection APIs. CI isolates native libpq at the OS level.
    patch.setattr(psycopg, "connect", block_postgresql)
    patch.setattr(psycopg.Connection, "connect", classmethod(block_postgresql))
    patch.setattr(psycopg.AsyncConnection, "connect", classmethod(block_postgresql))
    event.listen(Engine, "do_connect", require_memory_sqlite)
    config.add_cleanup(lambda: event.remove(Engine, "do_connect", require_memory_sqlite))


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"
