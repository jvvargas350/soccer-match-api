import asyncio
import contextlib
import os
import socket
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app import config, database
from app.main import app
from app.services import soccer_api


def test_app_import_uses_isolated_configuration() -> None:
    assert os.environ["PYTHON_DOTENV_DISABLED"] == "1"
    assert config.DATABASE_URL == "sqlite:///:memory:"
    assert config.API_FOOTBALL_KEY == ""
    assert config.API_FOOTBALL_BASE_URL == "https://example.invalid"
    with database.engine.connect() as connection:
        assert connection.scalar(text("SELECT 1")) == 1


def test_network_guard_blocks_locally_addressed_connections() -> None:
    with socket.socket() as connection:
        with pytest.raises(AssertionError, match="Network access is disabled"):
            connection.connect(("127.0.0.1", 9))


def test_sqlalchemy_rejects_postgresql() -> None:
    engine = create_engine("postgresql+psycopg://127.0.0.1:1/isolated")
    with pytest.raises(AssertionError, match="only connect to in-memory SQLite"):
        engine.connect()


def test_sqlalchemy_rejects_file_backed_sqlite(tmp_path: Path) -> None:
    database_file = tmp_path / "unexpected.db"
    engine = create_engine(f"sqlite:///{database_file}")
    with pytest.raises(AssertionError, match="only connect to in-memory SQLite"):
        engine.connect()
    assert not database_file.exists()


def test_native_postgresql_connections_are_blocked() -> None:
    with pytest.raises(AssertionError, match="PostgreSQL access is disabled"):
        psycopg.connect("host=127.0.0.1 port=1 dbname=isolated connect_timeout=1")
    with pytest.raises(AssertionError, match="PostgreSQL access is disabled"):
        psycopg.Connection.connect("host=127.0.0.1 port=1 dbname=isolated connect_timeout=1")


@pytest.mark.anyio
async def test_native_async_postgresql_connections_are_blocked() -> None:
    with pytest.raises(AssertionError, match="PostgreSQL access is disabled"):
        await psycopg.AsyncConnection.connect("host=127.0.0.1 port=1 dbname=isolated connect_timeout=1")


@pytest.mark.anyio
async def test_unmocked_provider_request_is_blocked(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(soccer_api, "API_FOOTBALL_KEY", "test-key")
    monkeypatch.setattr(soccer_api, "API_FOOTBALL_BASE_URL", "https://127.0.0.1:9")
    with pytest.raises(AssertionError, match="Network access is disabled"):
        await soccer_api.make_api_request("/fixtures", {})


def test_testclient_can_run_with_network_guard() -> None:
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_httpx_mock_transport_works_with_network_guards() -> None:
    import httpx

    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"mocked": True}))
    with httpx.Client(transport=transport) as client:
        assert client.get("https://example.invalid").json() == {"mocked": True}


def test_event_loop_wakeup() -> None:
    async def wakeup() -> None:
        loop = asyncio.get_running_loop()
        ready = loop.create_future()
        loop.call_soon_threadsafe(ready.set_result, True)
        assert await asyncio.wait_for(ready, timeout=5)

    asyncio.run(wakeup())


def test_internal_socketpair() -> None:
    # Exercise the Windows path even on Linux with native socketpair support.
    with contextlib.ExitStack() as stack:
        for factory in {socket.socketpair, getattr(socket, "_fallback_socketpair", socket.socketpair)}:
            reader, writer = factory()
            stack.enter_context(reader)
            stack.enter_context(writer)
            reader.settimeout(5)
            writer.sendall(b"x")
            assert reader.recv(1) == b"x"


@pytest.mark.parametrize("host", ["127.0.0.1", "192.0.2.1"])
def test_direct_network_operations_stay_blocked(host: str) -> None:
    target = (host, 9)
    with socket.socket() as stream, socket.socket(type=socket.SOCK_DGRAM) as datagram:
        for operation in (stream.connect, stream.connect_ex):
            with pytest.raises(AssertionError, match="Network access is disabled"):
                operation(target)
        with pytest.raises(AssertionError, match="Network access is disabled"):
            datagram.sendto(b"x", target)
