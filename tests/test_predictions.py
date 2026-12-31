"""Immutable predictions tests (issue #31). Offline, synthetic only."""
import hashlib
import json
import math
from datetime import UTC, datetime, timedelta

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pathlib import Path
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.db_models.match import MatchDB
from app.db_models.prediction import PredictionDB, SettlementDB
from app.main import create_app
from app.services.predictions import content_hash

REPO_ROOT = Path(__file__).resolve().parents[1]
CANONICAL = "a" * 64
BATCH = "b" * 64
KICKOFF = datetime(2026, 12, 20, 15, 0, tzinfo=UTC)

engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                       poolclass=StaticPool)
Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def payload(**over):
    data = dict(
        source="football-data", canonical_match_id=CANONICAL,
        kickoff=KICKOFF.isoformat(), model_name="dixon-coles",
        model_version="1.0.0", data_snapshot_batch_id=BATCH,
        contract_version="0.2.0",
        prediction_cutoff=(KICKOFF - timedelta(hours=2)).isoformat(),
        available_at=(KICKOFF - timedelta(days=1)).isoformat(),
        prob_home=0.5, prob_draw=0.3, prob_away=0.2, origin="backtest",
    )
    data.update(over)
    return data


@pytest.fixture
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    app = create_app()

    def override():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override
    with TestClient(app) as c:
        yield c
    Base.metadata.drop_all(bind=engine)


def test_create_get_list_and_hash(client):
    r = client.post("/predictions", json=payload())
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["settlement"] is None
    assert len(body["content_hash"]) == 64
    # Hash recomputes from stored immutable fields (tamper-evident).
    fields = {k: body[k] for k in (
        "source", "canonical_match_id", "model_name", "model_version",
        "data_snapshot_batch_id", "contract_version", "origin",
        "prob_home", "prob_draw", "prob_away")}
    for k in ("kickoff", "prediction_cutoff", "available_at"):
        fields[k] = datetime.fromisoformat(body[k])
    assert content_hash(fields) == body["content_hash"]
    got = client.get(f"/predictions/{body['id']}")
    assert got.status_code == 200 and got.json() == body
    listed = client.get("/predictions", params={"canonical_match_id": CANONICAL})
    assert listed.status_code == 200 and len(listed.json()) == 1
    assert client.get("/predictions/999").status_code == 404
    assert client.get("/predictions", params={"limit": 0}).status_code == 422


def test_idempotent_duplicate_and_conflict(client):
    first = client.post("/predictions", json=payload())
    again = client.post("/predictions", json=payload())
    assert first.status_code == 201 and again.status_code == 200
    assert again.json()["id"] == first.json()["id"]
    conflict = client.post("/predictions", json=payload(prob_home=0.6, prob_away=0.1))
    assert conflict.status_code == 409
    with Session() as db:
        assert len(db.scalars(select(PredictionDB)).all()) == 1


@pytest.mark.parametrize("over", [
    {"prob_home": 0.9},                                  # sum != 1
    {"prob_home": 0.0, "prob_draw": 0.5, "prob_away": 0.5},
    {"canonical_match_id": "XYZ"},
    {"data_snapshot_batch_id": "B" * 64},                # uppercase hex
    {"contract_version": "v1"},
    {"kickoff": "2026-12-20T15:00:00"},                  # naive datetime
    {"prediction_cutoff": KICKOFF.isoformat()},          # cutoff not < kickoff
    {"available_at": KICKOFF.isoformat()},               # available after cutoff
    {"api_fixture_id": 123},                             # extra / synthetic ID
    {"model_name": "  "},
])
def test_validation_rejected(client, over):
    assert client.post("/predictions", json=payload(**over)).status_code == 422


def test_settlement_grading_idempotent_conflict(client):
    pid = client.post("/predictions", json=payload()).json()["id"]
    early = client.post(f"/predictions/{pid}/settlement", json={
        "home_score": 2, "away_score": 1,
        "graded_at": (KICKOFF - timedelta(minutes=1)).isoformat()})
    assert early.status_code == 422
    body = {"home_score": 2, "away_score": 1,
            "graded_at": (KICKOFF + timedelta(hours=3)).isoformat()}
    r = client.post(f"/predictions/{pid}/settlement", json=body)
    assert r.status_code == 201, r.text
    s = r.json()
    assert s["outcome"] == "H"
    assert s["log_loss"] == pytest.approx(-math.log(0.5))
    assert s["brier_score"] == pytest.approx(0.25 + 0.09 + 0.04)
    again = client.post(f"/predictions/{pid}/settlement", json=body)
    assert again.status_code == 200 and again.json()["id"] == s["id"]
    conflict = client.post(f"/predictions/{pid}/settlement", json={
        **body, "home_score": 0, "away_score": 0})
    assert conflict.status_code == 409
    got = client.get(f"/predictions/{pid}").json()
    assert got["settlement"]["outcome"] == "H"
    missing = client.post("/predictions/999/settlement", json=body)
    assert missing.status_code == 404


def test_contract_compatibility_no_synthetic_ids(client):
    # Synthetic soccer-data-platform published_matches row fields.
    published = {"source": "football-data", "canonical_match_id": CANONICAL,
                 "contract_version": "0.2.0",
                 "available_at": (KICKOFF - timedelta(days=1)).isoformat(),
                 "api_fixture_id": None}
    data = payload(source=published["source"],
                   canonical_match_id=published["canonical_match_id"],
                   contract_version=published["contract_version"],
                   available_at=published["available_at"])
    assert client.post("/predictions", json=data).status_code == 201
    with Session() as db:
        assert db.scalars(select(MatchDB)).all() == []  # matches untouched


def test_api_key_required_when_configured(monkeypatch):
    monkeypatch.setenv("APP_API_KEY", "test-key-0123456789abcdef")
    monkeypatch.setenv("APP_ENV", "production")
    app = create_app()
    with TestClient(app) as c:
        assert c.get("/predictions").status_code == 401
        assert c.post("/predictions", json=payload()).status_code == 401
    monkeypatch.delenv("APP_API_KEY")
    app = create_app()  # production without key fails closed
    with TestClient(app) as c:
        assert c.get("/predictions").status_code == 503


def _migrated_engine():
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False},
                        poolclass=StaticPool)
    return eng


def _alembic(connection):
    cfg = Config(str(REPO_ROOT / "alembic.ini"))
    cfg.attributes["connection"] = connection
    return cfg


def test_migration_triggers_reject_update_delete_and_roundtrip():
    eng = _migrated_engine()
    with eng.connect() as conn:
        command.upgrade(_alembic(conn), "head")
        assert {"predictions", "prediction_settlements"} <= set(
            inspect(conn).get_table_names())
        conn.execute(text(
            "INSERT INTO predictions (source, canonical_match_id, kickoff,"
            " model_name, model_version, data_snapshot_batch_id,"
            " contract_version, prediction_cutoff, available_at, prob_home,"
            " prob_draw, prob_away, origin, content_hash) VALUES ('s', :c,"
            " '2026-12-20 15:00:00', 'm', '1', :b, '0.2.0',"
            " '2026-12-20 13:00:00', '2026-12-19 15:00:00', 0.5, 0.3, 0.2, 'backtest', :h)"),
            {"c": CANONICAL, "b": BATCH, "h": "c" * 64})
        conn.execute(text(
            "INSERT INTO prediction_settlements (prediction_id, outcome,"
            " home_score, away_score, log_loss, brier_score, graded_at,"
            " content_hash) VALUES (1, 'H', 2, 1, 0.69, 0.38,"
            " '2026-12-20 18:00:00', :h)"), {"h": "d" * 64})
        conn.commit()
        for sql in (
            "UPDATE predictions SET prob_home = 0.9 WHERE id = 1",
            "DELETE FROM predictions WHERE id = 1",
            "UPDATE prediction_settlements SET outcome = 'A' WHERE id = 1",
            "DELETE FROM prediction_settlements WHERE id = 1",
        ):
            with pytest.raises(IntegrityError, match="immutable"):
                conn.execute(text(sql))
            conn.rollback()
        # ORM update/delete also rejected by triggers.
        with Session(bind=eng) as db:
            row = db.get(PredictionDB, 1)
            row.prob_home = 0.9
            with pytest.raises(IntegrityError, match="immutable"):
                db.commit()
            db.rollback()
            db.delete(db.get(SettlementDB, 1))
            with pytest.raises(IntegrityError, match="immutable"):
                db.commit()
            db.rollback()
        command.downgrade(_alembic(conn), "f3b2945a5feb")
        tables = set(inspect(conn).get_table_names())
        assert "predictions" not in tables
        assert "prediction_settlements" not in tables
        command.upgrade(_alembic(conn), "head")
        assert "predictions" in set(inspect(conn).get_table_names())


def test_live_cannot_be_backdated_but_backtest_can(client):
    assert client.post("/predictions", json=payload(origin="live")).status_code == 422
    future = datetime.now(UTC) + timedelta(days=2)
    live = payload(origin="live", kickoff=future.isoformat(),
                   prediction_cutoff=(future - timedelta(hours=2)).isoformat(),
                   available_at=(future - timedelta(days=1)).isoformat())
    # Cutoff is in the future relative to server clock: also rejected.
    assert client.post("/predictions", json=live).status_code == 422
    live["prediction_cutoff"] = datetime.now(UTC).isoformat()
    live["available_at"] = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    assert client.post("/predictions", json=live).status_code == 201


def test_future_graded_at_rejected(client):
    pid = client.post("/predictions", json=payload()).json()["id"]
    r = client.post(f"/predictions/{pid}/settlement", json={
        "home_score": 1, "away_score": 0,
        "graded_at": (datetime.now(UTC) + timedelta(days=1)).isoformat()})
    assert r.status_code == 422


@pytest.mark.parametrize("score,outcome,prob", [((1, 1), "D", 0.3), ((0, 2), "A", 0.2)])
def test_draw_and_away_grading(client, score, outcome, prob):
    pid = client.post("/predictions", json=payload()).json()["id"]
    r = client.post(f"/predictions/{pid}/settlement", json={
        "home_score": score[0], "away_score": score[1],
        "graded_at": (KICKOFF + timedelta(hours=3)).isoformat()})
    assert r.status_code == 201
    assert r.json()["outcome"] == outcome
    assert r.json()["log_loss"] == pytest.approx(-math.log(prob))


def test_equivalent_timezone_replay_is_idempotent(client):
    first = client.post("/predictions", json=payload())
    shifted = payload(
        kickoff="2026-12-20T16:00:00+01:00",
        prediction_cutoff="2026-12-20T14:00:00+01:00",
        available_at="2026-12-19T16:00:00+01:00")
    again = client.post("/predictions", json=shifted)
    assert again.status_code == 200
    assert again.json()["id"] == first.json()["id"]


def test_live_replay_after_kickoff_returns_original(client):
    now = datetime.now(UTC)
    live = payload(origin="live", kickoff=(now + timedelta(hours=2)).isoformat(),
                   prediction_cutoff=now.isoformat(),
                   available_at=(now - timedelta(hours=1)).isoformat())
    first = client.post("/predictions", json=live)
    assert first.status_code == 201
    # Simulate retry after kickoff at service level with injected clock.
    from app.models.prediction import PredictionCreate
    from app.services.predictions import create_prediction
    with Session() as db:
        record, created = create_prediction(
            db, PredictionCreate(**live), now=now + timedelta(hours=5))
    assert not created and record.id == first.json()["id"]


def test_cursor_pagination(client):
    ids = []
    for i in range(3):
        ids.append(client.post("/predictions", json=payload(
            canonical_match_id=f"{i:064x}")).json()["id"])
    page = client.get("/predictions", params={"limit": 2}).json()
    assert [r["id"] for r in page] == ids[:2]
    rest = client.get("/predictions", params={
        "limit": 2, "after_id": page[-1]["id"]}).json()
    assert [r["id"] for r in rest] == ids[2:]
