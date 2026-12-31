"""Append-only forecasts and grades. Each write owns its session transaction."""
import hashlib
import json
import math
from datetime import UTC, datetime, timedelta
from typing import TypeVar

from sqlalchemy import Select, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db_models.prediction import PredictionDB, SettlementDB
from app.models.prediction import PredictionCreate, PredictionOut, SettlementCreate, SettlementOut

MAX_LIMIT = 100
MAX_OFFSET = 100_000
KEY_FIELDS = (
    "source", "canonical_match_id", "model_name", "model_version",
    "data_snapshot_batch_id", "prediction_cutoff",
)
Record = TypeVar("Record", PredictionDB, SettlementDB)


class PredictionConflict(Exception):
    """An existing key already identifies different content."""


def content_hash(fields: dict[str, object]) -> str:
    canonical = {}
    for key, value in fields.items():
        if isinstance(value, datetime):
            value = value.astimezone(UTC).isoformat()
        elif isinstance(value, float):
            value = repr(value)
        canonical[key] = value
    payload = json.dumps(canonical, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def _insert_once(
    db: Session, lookup: Select[tuple[Record]], candidate: Record
) -> tuple[Record, bool]:
    existing = db.scalar(lookup)
    if existing is None:
        db.add(candidate)
        try:
            db.commit()
        except IntegrityError:
            # A concurrent insert may have won between lookup and commit.
            db.rollback()
            existing = db.scalar(lookup)
            if existing is None:
                raise
        else:
            return candidate, True
    if existing.content_hash != candidate.content_hash:
        raise PredictionConflict("Different content already exists for this key")
    return existing, False


def create_prediction(db: Session, data: PredictionCreate,
                      now: datetime | None = None) -> tuple[PredictionOut, bool]:
    fields = data.model_dump()
    # SQLite strips offsets, so persist UTC even before binding the lookup.
    for key in ("kickoff", "available_at", "prediction_cutoff"):
        fields[key] = fields[key].astimezone(UTC)
    lookup = select(PredictionDB).filter_by(**{k: fields[k] for k in KEY_FIELDS})
    candidate = PredictionDB(**fields, content_hash=content_hash(fields))
    existing = db.scalar(lookup)
    if existing is not None:
        # Idempotent replay wins over clock checks: a retry after kickoff
        # still returns the original record.
        if existing.content_hash != candidate.content_hash:
            raise PredictionConflict("Different content already exists for this key")
        return PredictionOut.model_validate(existing), False
    now = (now or datetime.now(UTC)).astimezone(UTC)
    if data.origin == "live" and not (
            now - timedelta(hours=24) <= data.prediction_cutoff
            <= now + timedelta(minutes=5)
            and data.kickoff > now):
        # A live forecast cannot be backdated after kickoff/result, nor
        # claim a stale cutoff; historical imports declare origin="backtest".
        raise ValueError("Live prediction cutoff must be within 24h and kickoff future")
    record, created = _insert_once(db, lookup, candidate)
    return PredictionOut.model_validate(record), created


def get_prediction(db: Session, prediction_id: int) -> PredictionOut | None:
    record = db.get(PredictionDB, prediction_id, populate_existing=True)
    return PredictionOut.model_validate(record) if record else None


def list_predictions(
    db: Session, limit: int = 50, offset: int = 0,
    canonical_match_id: str | None = None, model_name: str | None = None,
    after_id: int | None = None,
) -> list[PredictionOut]:
    if not 1 <= limit <= MAX_LIMIT or not 0 <= offset <= MAX_OFFSET:
        raise ValueError("Pagination out of bounds")
    query = select(PredictionDB)
    if after_id is not None:
        # Cursor pagination reaches records beyond the offset cap.
        query = query.where(PredictionDB.id > after_id)
    if canonical_match_id is not None:
        query = query.where(PredictionDB.canonical_match_id == canonical_match_id)
    if model_name is not None:
        query = query.where(PredictionDB.model_name == model_name)
    query = query.order_by(PredictionDB.id).limit(limit).offset(offset)
    return [PredictionOut.model_validate(row) for row in db.scalars(query)]


def settle_prediction(
    db: Session, prediction_id: int, data: SettlementCreate,
    now: datetime | None = None,
) -> tuple[SettlementOut, bool] | None:
    prediction = get_prediction(db, prediction_id)
    if prediction is None:
        return None
    graded_at = data.graded_at.astimezone(UTC)
    if graded_at < prediction.kickoff:
        raise ValueError("Cannot grade before kickoff")
    server_now = (now or datetime.now(UTC)).astimezone(UTC)
    if server_now < prediction.kickoff:
        raise ValueError("Cannot grade before kickoff")
    if graded_at > server_now + timedelta(minutes=5):
        raise ValueError("Cannot grade in the future")

    outcome = "D"
    if data.home_score > data.away_score:
        outcome = "H"
    elif data.home_score < data.away_score:
        outcome = "A"
    probabilities = {
        "H": prediction.prob_home, "D": prediction.prob_draw, "A": prediction.prob_away,
    }
    fields = dict(
        prediction_id=prediction_id, graded_at=graded_at, outcome=outcome,
        home_score=data.home_score, away_score=data.away_score,
        log_loss=-math.log(probabilities[outcome]),
        brier_score=sum((p - (key == outcome)) ** 2 for key, p in probabilities.items()),
    )
    lookup = select(SettlementDB).filter_by(prediction_id=prediction_id)
    candidate = SettlementDB(**fields, content_hash=content_hash(fields))
    record, created = _insert_once(db, lookup, candidate)
    return SettlementOut.model_validate(record), created
