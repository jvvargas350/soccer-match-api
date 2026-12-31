from datetime import date

from fastapi import APIRouter, Depends, Query, Path

from app.models.match import Match, MatchDetail

from sqlalchemy.orm import Session

from app.database import get_db

from app.services.soccer_api import (
    get_matches_by_date,
    get_match_by_id,
    get_match_statistics,
    save_match_to_database
)

router = APIRouter(
    prefix="/matches",
    tags=["Matches"]
)

@router.get("/today", response_model=list[Match])
async def today_matches(league_id: int | None = Query(default=None, gt=0, le=2_147_483_647),
    season: int | None = Query(default=None, ge=2000, le=2100)
    ):
    today = date.today().isoformat()
    return await get_matches_by_date(today,
        league_id,
        season)

@router.get("/date/{match_date}", response_model=list[Match])
async def matches_by_date(match_date: date = Path(ge=date(2000, 1, 1), le=date(2100, 12, 31)),
    league_id: int | None = Query(default=None, gt=0, le=2_147_483_647),
    season: int | None = Query(default=None, ge=2000, le=2100)
    ):
    return await get_matches_by_date(match_date.isoformat(),
        league_id,
        season)

@router.get("/{fixture_id}/statistics")
async def match_statistics(
    fixture_id: int = Path(gt=0, le=2_147_483_647)
    ):
    return await get_match_statistics(fixture_id)

@router.get("/{fixture_id}", response_model=MatchDetail)
async def match_by_id(
    fixture_id: int = Path(gt=0, le=2_147_483_647)
    ):
    return await get_match_by_id(fixture_id)

@router.post("/{fixture_id}/save")
async def save_match(
    fixture_id: int = Path(gt=0, le=2_147_483_647),
    db: Session = Depends(get_db)
):
    match = await save_match_to_database(
        fixture_id=fixture_id,
        db=db
    )

    return {
        "message": "Match saved successfully",
        "match": {
            "id": match.id,
            "api_fixture_id": match.api_fixture_id,
            "league_id": match.league_id,
            "home_team_id": match.home_team_id,
            "away_team_id": match.away_team_id,
            "kickoff": match.kickoff,
            "status": match.status,
            "home_score": match.home_score,
            "away_score": match.away_score,
            "venue": match.venue,
            "city": match.city,
            "referee": match.referee
        }
    }