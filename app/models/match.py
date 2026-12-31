from datetime import datetime
from pydantic import BaseModel, Field, field_serializer

class Match(BaseModel):
    fixture_id: int
    league: str
    home_team: str
    away_team: str
    kickoff: datetime
    status: str
    home_score: int | None = None
    away_score: int | None = None
    
class MatchEvent(BaseModel):
    elapsed: int | None = None 
    extra: int | None = None
    team: str
    player: str | None = None
    assist: str | None = None
    event_type: str
    detail: str
    
class TeamStats(BaseModel):
    shots_on_goal: int | None = None
    shots_off_goal: int | None = None
    total_shots: int | None = None
    blocked_shots: int | None = None
    possession: str | None = None
    corners: int | None = None
    offsides: int | None = None
    fouls: int | None = None
    yellow_cards: int | None = None
    red_cards: int | None = None
    
class MatchDetail(Match):
    venue: str | None = None
    city: str | None = None
    referee: str | None = None
    events: list[MatchEvent] = Field(default_factory=list)
    home_stats: TeamStats | None = None
    away_stats: TeamStats | None = None

class MatchStatistics(BaseModel):
    home: TeamStats | None
    away: TeamStats | None


class MatchSaveData(BaseModel):
    id: int
    api_fixture_id: int
    league_id: int | None
    home_team_id: int | None
    away_team_id: int | None
    kickoff: datetime = Field(json_schema_extra={"format": "date-time"})
    status: str
    home_score: int | None
    away_score: int | None
    venue: str | None
    city: str | None
    referee: str | None

    @field_serializer("kickoff", when_used="json")
    def serialize_kickoff(self, value: datetime) -> str:
        # Preserve FastAPI's original UTC offset (+00:00) instead of Z.
        return value.isoformat()


class SaveMatchResponse(BaseModel):
    message: str
    match: MatchSaveData
