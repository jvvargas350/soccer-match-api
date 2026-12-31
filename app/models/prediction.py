from datetime import UTC, datetime
from math import fsum, isclose
from typing import Annotated, Literal, Self

from pydantic import (
    AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints,
    field_validator, model_validator,
)

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Digest = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[0-9a-f]{64}$")]
Probability = Annotated[float, Field(gt=0, lt=1, allow_inf_nan=False)]
Score = Annotated[int, Field(strict=True, ge=0, le=30)]


class PredictionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    source: Name
    canonical_match_id: Digest
    kickoff: AwareDatetime
    model_name: Name
    model_version: str = Field(min_length=1, max_length=50)
    data_snapshot_batch_id: Digest
    contract_version: str = Field(max_length=20, pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")
    prediction_cutoff: AwareDatetime
    available_at: AwareDatetime
    prob_home: Probability
    prob_draw: Probability
    prob_away: Probability
    origin: Literal["live", "backtest"] = "live"

    @model_validator(mode="after")
    def check_forecast(self) -> Self:
        if not self.available_at <= self.prediction_cutoff < self.kickoff:
            raise ValueError("Expected available_at <= prediction_cutoff < kickoff")
        total = fsum((self.prob_home, self.prob_draw, self.prob_away))
        if not isclose(total, 1, abs_tol=1e-6):
            raise ValueError("Probabilities must sum to one")
        return self


class SettlementCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    home_score: Score
    away_score: Score
    graded_at: AwareDatetime


class StoredRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    content_hash: Digest
    created_at: AwareDatetime

    @field_validator("created_at", "graded_at", "kickoff", "prediction_cutoff",
                     "available_at", mode="before", check_fields=False)
    @classmethod
    def restore_sqlite_utc(cls, value: datetime) -> datetime:
        if isinstance(value, datetime) and value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value


class SettlementOut(SettlementCreate, StoredRecord):
    prediction_id: int
    outcome: Literal["H", "D", "A"]
    log_loss: float
    brier_score: float


class PredictionOut(PredictionCreate, StoredRecord):
    settlement: SettlementOut | None
