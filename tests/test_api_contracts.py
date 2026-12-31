from datetime import datetime
from types import SimpleNamespace
from unittest.mock import ANY, AsyncMock, Mock

import pytest
from fastapi.testclient import TestClient

from app.database import get_db
from app.main import app
from app.routes import leagues, matches, players, saved, teams


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setitem(app.dependency_overrides, get_db, lambda: object())
    return TestClient(app)


def test_save_team(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    team = {
        "id": 1, "api_team_id": 42, "name": "United", "code": None,
        "country": "England", "founded": None, "national": False, "logo": None,
    }
    save = AsyncMock(return_value=SimpleNamespace(**team))
    monkeypatch.setattr(teams, "save_team_to_database", save)

    response = client.post("/teams/42/save")
    assert response.status_code == 200
    assert response.json() == {"message": "Team saved successfully", "team": team}
    saved_team = response.json()["team"]
    assert type(saved_team["id"]) is int
    assert type(saved_team["api_team_id"]) is int
    assert type(saved_team["national"]) is bool


def test_save_league(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    league = {
        "id": 2, "api_league_id": 39, "name": "Premier League", "league_type": "League",
        "logo": None, "country": None, "country_code": None, "flag": None,
    }
    save = AsyncMock(return_value=SimpleNamespace(**league))
    monkeypatch.setattr(leagues, "save_league_to_database", save)

    response = client.post("/leagues/39/save")
    assert response.status_code == 200
    assert response.json() == {"message": "League saved successfully", "league": league}
    saved_league = response.json()["league"]
    assert type(saved_league["id"]) is int
    assert type(saved_league["api_league_id"]) is int


@pytest.mark.parametrize("kickoff", [
    "2026-05-01T15:00:00+00:00",
    "2026-05-01T15:00:00",
    "2026-05-01T15:00:00+05:30",
])
def test_save_match(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, kickoff: str
) -> None:
    match = {
        "id": 3, "api_fixture_id": 99, "league_id": None,
        "home_team_id": None, "away_team_id": None,
        "kickoff": kickoff, "status": "Not Started",
        "home_score": None, "away_score": None, "venue": None,
        "city": None, "referee": None,
    }
    record = SimpleNamespace(**match)
    record.kickoff = datetime.fromisoformat(kickoff)
    monkeypatch.setattr(matches, "save_match_to_database", AsyncMock(return_value=record))

    response = client.post("/matches/99/save")
    assert response.status_code == 200
    assert response.json() == {"message": "Match saved successfully", "match": match}
    saved_match = response.json()["match"]
    assert type(saved_match["id"]) is int
    assert type(saved_match["api_fixture_id"]) is int


@pytest.mark.parametrize("available", [True, False])
def test_statistics(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, available: bool
) -> None:
    stats = {
        "shots_on_goal": 3, "shots_off_goal": 1, "total_shots": 4,
        "blocked_shots": None, "possession": "55%", "corners": 2,
        "offsides": 0, "fouls": 5, "yellow_cards": 1, "red_cards": None,
    }
    expected = {"home": stats, "away": {**stats, "possession": "45%"}} if available else {
        "home": None, "away": None,
    }
    monkeypatch.setattr(matches, "get_match_statistics", AsyncMock(return_value=expected))

    response = client.get("/matches/99/statistics")
    assert response.status_code == 200
    assert response.json() == expected


def test_statistics_normalization(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    # Intentionally normalize numeric strings using the same TeamStats contract as MatchDetail.
    stats = {"home": {"corners": "3", "blocked_shots": None}, "away": None}
    monkeypatch.setattr(matches, "get_match_statistics", AsyncMock(return_value=stats))

    response = client.get("/matches/99/statistics")
    assert response.status_code == 200
    home = response.json()["home"]
    assert home["corners"] == 3
    assert type(home["corners"]) is int
    assert home["blocked_shots"] is None


@pytest.mark.parametrize("season", [2000, 2100])
def test_player_boundaries(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, season: int
) -> None:
    player_id = 2_147_483_647
    fetch = AsyncMock(return_value={"player_id": player_id, "name": "Alex"})
    monkeypatch.setattr(players, "get_player_by_id", fetch)

    response = client.get(f"/players/{player_id}?season={season}")
    assert response.status_code == 200
    fetch.assert_awaited_once_with(player_id, season)


def test_response_schemas(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    for method, path, model in [
        ("post", "/teams/{team_id}/save", "SaveTeamResponse"),
        ("post", "/leagues/{league_id}/save", "SaveLeagueResponse"),
        ("post", "/matches/{fixture_id}/save", "SaveMatchResponse"),
        ("get", "/matches/{fixture_id}/statistics", "MatchStatistics"),
    ]:
        content = spec["paths"][path][method]["responses"]["200"]["content"]
        assert content["application/json"]["schema"]["$ref"] == f"#/components/schemas/{model}"
        assert model in spec["components"]["schemas"]
    kickoff = spec["components"]["schemas"]["MatchSaveData"]["properties"]["kickoff"]
    assert kickoff["format"] == "date-time"


@pytest.mark.parametrize("url", [
    "/teams/0",
    "/teams/2147483648",
    "/players/1/statistics?season=2025&league_id=0",
    "/players/1/statistics?season=2025&league_id=2147483648",
    "/players/1/statistics?season=2025",
    "/players/1?season=1999",
    "/players/1?season=2101",
    "/players/1",
    "/matches/today?league_id=0",
    "/matches/today?league_id=2147483648",
    "/matches/today?season=1999",
    "/matches/today?season=2101",
    "/saved/matches?sort_by=status",
    "/saved/matches?sort_order=up",
])
def test_invalid_parameters(client: TestClient, url: str) -> None:
    assert client.get(url).status_code == 422


def test_today_defaults(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    fetch = AsyncMock(return_value=[])
    monkeypatch.setattr(matches, "get_matches_by_date", fetch)
    response = client.get("/matches/today")
    assert response.status_code == 200
    assert response.json() == []
    fetch.assert_awaited_once_with(ANY, None, None)


def test_saved_defaults(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    page = {"total": 0, "limit": 20, "offset": 0, "has_next": False, "matches": []}
    fetch = Mock(return_value=page)
    monkeypatch.setattr(saved, "get_saved_matches", fetch)
    response = client.get("/saved/matches")
    assert response.status_code == 200
    assert response.json() == page
    fetch.assert_called_once_with(
        db=ANY, league_id=None, team_id=None, status=None, limit=20, offset=0,
        sort_by="kickoff", sort_order="desc",
    )
