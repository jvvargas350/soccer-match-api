from pathlib import Path

from unittest.mock import AsyncMock, Mock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import create_app

KEY = "synthetic-client-key"


def test_example_api_key_is_empty() -> None:
    example = Path(__file__).resolve().parents[1] / ".env.example"
    keys = [line for line in example.read_text().splitlines() if line.startswith("APP_API_KEY=")]
    assert keys == ["APP_API_KEY="]


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("APP_API_KEY", KEY)
    return TestClient(create_app())


@pytest.mark.parametrize("headers", [{}, {"X-API-Key": "wrong-secret"}])
@pytest.mark.parametrize("method,path", [
    ("POST", "/matches/1/save"),
    ("POST", "/teams/1/save"),
    ("POST", "/leagues/1/save"),
    ("GET", "/matches/today"),
    ("GET", "/players/1?season=2025"),
    ("GET", "/teams/1"),
    ("GET", "/leagues/1"),
    ("GET", "/saved/matches"),
    ("GET", "/saved/matches/1"),
])
def test_rejected_before_io(client: TestClient, method: str, path: str,
                            headers: dict[str, str], caplog: pytest.LogCaptureFixture) -> None:
    with patch("app.database.SessionLocal") as session, patch(
        "app.services.soccer_api.make_api_request"
    ) as provider:
        response = client.request(method, path, headers=headers)
        session.assert_not_called()
        provider.assert_not_called()
    assert response.status_code == 401
    assert response.json() == {"detail": "Unauthorized"}
    assert KEY not in caplog.text and "wrong-secret" not in caplog.text
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("key", [None, "", "x" * 15, " " * 16])
@pytest.mark.parametrize("environment", ["production", "prod", "staging", "developmnt", ""])
def test_production_rules(monkeypatch: pytest.MonkeyPatch, key: str | None,
                          environment: str) -> None:
    monkeypatch.setenv("APP_ENV", environment)
    if key is not None:
        monkeypatch.setenv("APP_API_KEY", key)
    client = TestClient(create_app())
    with patch("app.database.SessionLocal") as session:
        response = client.post("/teams/1/save", headers={"X-API-Key": key or ""})
        session.assert_not_called()
    assert response.status_code == 503
    assert response.json() == {"detail": "Service unavailable"}
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404
    assert client.get("/health").status_code == 200


@pytest.mark.parametrize("path", ["/", "/health"])
def test_public(client: TestClient, path: str) -> None:
    response = client.get(path)
    assert response.status_code == 200
    assert_security_headers(response)


def assert_security_headers(response: httpx.Response) -> None:
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize("key", [None, "  \t "])
def test_local(caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch,
               key: str | None) -> None:
    if key is not None:
        monkeypatch.setenv("APP_API_KEY", key)
    client = TestClient(create_app())
    assert "authentication is disabled" in caplog.text
    with patch("app.services.soccer_api.make_api_request", return_value={"response": []}):
        assert client.get("/matches/today").status_code == 200


@pytest.mark.parametrize("key", [KEY, f"  {KEY}\t"])
def test_authorized(monkeypatch: pytest.MonkeyPatch, key: str) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("APP_API_KEY", key)
    client = TestClient(create_app())
    with patch("app.services.soccer_api.make_api_request", return_value={"response": []}) as api:
        assert client.get("/matches/today").status_code == 401
        response = client.get("/matches/today", headers={"X-API-Key": KEY})
        assert response.status_code == 200
        assert response.json() == []
        api.assert_awaited_once()


@pytest.mark.parametrize("path", [
    "/leagues/0", "/matches/-1", "/teams/0", "/players/0?season=2025",
    "/saved/matches/0", "/saved/matches?limit=101", "/saved/matches?offset=100001",
    "/saved/matches?offset=-1", "/saved/matches?status=" + "x" * 101,
    "/matches/date/2025-02-29", "/matches/date/2101-01-01", "/matches/today?season=1999",
])
def test_bounds(client: TestClient, path: str) -> None:
    with patch("app.services.soccer_api.make_api_request") as api:
        assert client.get(path, headers={"X-API-Key": KEY}).status_code == 422
        api.assert_not_called()


def test_provider_error(client: TestClient, monkeypatch: pytest.MonkeyPatch,
                        caplog: pytest.LogCaptureFixture) -> None:
    secret = "synthetic-provider-key"
    monkeypatch.setattr("app.services.soccer_api.API_FOOTBALL_KEY", secret)
    upstream = Mock()
    upstream.json.return_value = {"errors": {"message": secret}}
    monkeypatch.setattr(httpx.AsyncClient, "get", AsyncMock(return_value=upstream))
    response = client.get("/matches/today", headers={"X-API-Key": KEY})
    assert response.status_code == 502
    for value in (KEY, secret):
        assert value not in response.text + caplog.text


def test_authorized_save(client: TestClient) -> None:
    team = dict(team_id=1, name="Test FC", code=None, country="England",
                founded=None, national=False, logo=None)
    with patch("app.database.SessionLocal") as session, patch(
        "app.services.soccer_api.get_team_by_id", return_value=team
    ) as lookup:
        db = session.return_value
        db.query.return_value.filter.return_value.first.return_value = None
        # Simulate the database-generated primary key on the refreshed team.
        db.refresh.side_effect = lambda record: setattr(record, "id", 17)
        response = client.post("/teams/1/save", headers={"X-API-Key": KEY})
        assert response.status_code == 200
        assert response.json()["team"]["api_team_id"] == 1
        assert response.json()["team"]["id"] == 17
        lookup.assert_awaited_once_with(1)
        db.add.assert_called_once()
        db.commit.assert_called_once()


@pytest.mark.parametrize("path", ["/", "/health"])
def test_public_head(client: TestClient, path: str) -> None:
    response = client.head(path)
    assert response.status_code == 200
    assert response.content == b""
    assert_security_headers(response)


def test_dev_docs_with_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("APP_ENV")
    monkeypatch.setenv("APP_API_KEY", KEY)
    client = TestClient(create_app())
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 200


def test_unhandled_error() -> None:
    app = create_app()

    @app.get("/failure")
    def fail() -> None:
        raise RuntimeError("private details")

    response = TestClient(app, raise_server_exceptions=False).get("/failure")
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal Server Error"}
    assert_security_headers(response)


@pytest.mark.parametrize("path", [
    "/saved/matches/999999999999999999999999",
    "/saved/matches?team_id=2147483648",
    "/saved/matches?league_id=2147483648",
    "/matches/2147483648",
    "/matches/today?league_id=2147483648",
    "/players/2147483648?season=2025",
    "/players/1/statistics?season=2025&league_id=2147483648",
    "/teams/2147483648",
    "/leagues/2147483648",
])
def test_oversized_ids_before_io(client: TestClient, path: str) -> None:
    with patch("app.database.SessionLocal") as session, patch(
        "app.services.soccer_api.make_api_request"
    ) as provider:
        response = client.get(path, headers={"X-API-Key": KEY})
        assert response.status_code == 422
        provider.assert_not_called()
        # FastAPI may construct a lazy session before validating parameters.
        assert all(call_name == "close" for call_name, _, _ in session.return_value.method_calls)
