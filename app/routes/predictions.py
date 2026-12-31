from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.prediction import Digest, Name, PredictionCreate, PredictionOut, SettlementCreate, SettlementOut
from app.services import predictions as service

router = APIRouter(prefix="/predictions", tags=["predictions"])
Database = Annotated[Session, Depends(get_db)]
PredictionId = Annotated[int, Path(gt=0, le=2_147_483_647)]


@router.post("", status_code=201, responses={200: {"model": PredictionOut}})
def create_prediction(data: PredictionCreate, response: Response, db: Database) -> PredictionOut:
    try:
        record, created = service.create_prediction(db, data)
    except service.PredictionConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if not created:
        response.status_code = 200
    return record


@router.get("")
def list_predictions(
    db: Database,
    limit: Annotated[int, Query(ge=1, le=service.MAX_LIMIT)] = 50,
    offset: Annotated[int, Query(ge=0, le=service.MAX_OFFSET)] = 0,
    canonical_match_id: Digest | None = None,
    model_name: Name | None = None,
    after_id: Annotated[int, Query(ge=0)] | None = None,
) -> list[PredictionOut]:
    return service.list_predictions(db, limit, offset, canonical_match_id, model_name, after_id)


@router.get("/{prediction_id}")
def get_prediction(prediction_id: PredictionId, db: Database) -> PredictionOut:
    record = service.get_prediction(db, prediction_id)
    if record is None:
        raise HTTPException(404, "Prediction not found")
    return record


@router.post("/{prediction_id}/settlement", status_code=201, responses={200: {"model": SettlementOut}})
def settle_prediction(
    prediction_id: PredictionId, data: SettlementCreate, response: Response, db: Database,
) -> SettlementOut:
    try:
        result = service.settle_prediction(db, prediction_id, data)
    except service.PredictionConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if result is None:
        raise HTTPException(404, "Prediction not found")
    record, created = result
    if not created:
        response.status_code = 200
    return record
