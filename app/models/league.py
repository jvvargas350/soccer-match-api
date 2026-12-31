from pydantic import BaseModel

class League(BaseModel):
    league_id: int
    name: str
    league_type: str
    logo: str | None = None
    country: str | None = None
    country_code: str | None = None
    flag: str | None = None

class LeagueSaveData(BaseModel):
    id: int
    api_league_id: int
    name: str
    league_type: str
    logo: str | None
    country: str | None
    country_code: str | None
    flag: str | None


class SaveLeagueResponse(BaseModel):
    message: str
    league: LeagueSaveData
