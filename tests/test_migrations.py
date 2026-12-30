"""Alembic migration repair tests (issue #3).

These run against isolated in-memory SQLite under the existing pytest
guards. PostgreSQL is validated two ways: offline SQL generation for the
PostgreSQL dialect here, and a real disposable PostgreSQL service in CI
(see tests/postgres_migration_check.py and the postgres-migrations job).
No test connects to a personal or production database.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.pool import StaticPool

from app.database import Base
import app.db_models  # noqa: F401  (register models on Base.metadata)

REPO_ROOT = Path(__file__).resolve().parents[1]
HEAD_REVISION = "f3b2945a5feb"

EXPECTED_INDEXES = {
    "ix_leagues_api_league_id",
    "ix_teams_api_team_id",
    "ix_matches_api_fixture_id",
    "ix_matches_away_team_id",
    "ix_matches_created_at",
    "ix_matches_home_team_id",
    "ix_matches_kickoff",
    "ix_matches_league_id",
    "ix_matches_status",
}


def _engine():
    return create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )


def _alembic_config(connection) -> Config:
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.attributes["connection"] = connection
    return config


def _upgrade(connection, revision: str = "head") -> None:
    command.upgrade(_alembic_config(connection), revision)


def _insert_sample_rows(connection) -> None:
    connection.execute(
        text(
            "INSERT INTO leagues (id, api_league_id, name, league_type,"
            " country) VALUES (1, 39, 'Premier League', 'League', 'England')"
        )
    )
    connection.execute(
        text(
            "INSERT INTO teams (id, api_team_id, name, country, national)"
            " VALUES (1, 42, 'Arsenal', 'England', 0),"
            " (2, 49, 'Chelsea', 'England', 0)"
        )
    )
    connection.execute(
        text(
            "INSERT INTO matches (id, api_fixture_id, league_id,"
            " home_team_id, away_team_id, kickoff, status)"
            " VALUES (1, 1001, 1, 1, 2, '2026-12-30 20:00:00', 'NS')"
        )
    )
    connection.commit()


def _assert_head_schema(connection) -> None:
    inspector = inspect(connection)
    assert {"leagues", "teams", "matches"} <= set(inspector.get_table_names())

    match_columns = {
        column["name"] for column in inspector.get_columns("matches")
    }
    assert "created_at" in match_columns
    assert "kickoff" in match_columns

    foreign_keys = {
        (fk["constrained_columns"][0], fk["referred_table"])
        for fk in inspector.get_foreign_keys("matches")
    }
    assert foreign_keys == {
        ("league_id", "leagues"),
        ("home_team_id", "teams"),
        ("away_team_id", "teams"),
    }

    for table, column in (
        ("leagues", "api_league_id"),
        ("teams", "api_team_id"),
        ("matches", "api_fixture_id"),
    ):
        uniques = {
            tuple(constraint["column_names"])
            for constraint in inspector.get_unique_constraints(table)
        } | {
            # SQLite renders column-level UNIQUE as a unique index.
            tuple(index["column_names"])
            for index in inspector.get_indexes(table)
            if index["unique"]
        }
        assert (column,) in uniques, f"{table}.{column} must be unique"

    index_names = {
        index["name"]
        for table in ("leagues", "teams", "matches")
        for index in inspector.get_indexes(table)
    }
    assert EXPECTED_INDEXES <= index_names

    version = connection.execute(
        text("SELECT version_num FROM alembic_version")
    ).scalar_one()
    assert version == HEAD_REVISION


def test_fresh_database_upgrades_to_head() -> None:
    engine = _engine()
    with engine.connect() as connection:
        _upgrade(connection)
        _assert_head_schema(connection)


def test_repeated_upgrade_is_idempotent_and_preserves_data() -> None:
    engine = _engine()
    with engine.connect() as connection:
        _upgrade(connection)
        _insert_sample_rows(connection)
        created_at = connection.execute(
            text("SELECT created_at FROM matches WHERE id = 1")
        ).scalar_one()
        assert created_at is not None

        _upgrade(connection)  # second run must be a no-op
        _assert_head_schema(connection)
        row = connection.execute(
            text(
                "SELECT api_fixture_id, league_id, home_team_id,"
                " away_team_id, created_at FROM matches WHERE id = 1"
            )
        ).one()
        assert row[:4] == (1001, 1, 1, 2)
        assert row[4] == created_at


def test_existing_create_all_database_is_adopted_without_data_loss() -> None:
    """Schema created outside Alembic, no alembic_version: upgrade adopts."""
    engine = _engine()
    with engine.connect() as connection:
        Base.metadata.create_all(bind=connection)
        connection.commit()
        _insert_sample_rows(connection)

        _upgrade(connection)
        _assert_head_schema(connection)
        assert connection.execute(
            text("SELECT COUNT(*) FROM matches")
        ).scalar_one() == 1
        assert connection.execute(
            text("SELECT name FROM leagues WHERE id = 1")
        ).scalar_one() == "Premier League"


def test_partially_migrated_database_upgrades_preserving_rows() -> None:
    """Database stamped at the initial revision with data upgrades to head."""
    engine = _engine()
    with engine.connect() as connection:
        _upgrade(connection, "1793f2b271e7")
        _insert_sample_rows(connection)

        _upgrade(connection)
        _assert_head_schema(connection)
        row = connection.execute(
            text("SELECT api_fixture_id, created_at FROM matches WHERE id = 1")
        ).one()
        assert row[0] == 1001
        assert row[1] is not None  # backfilled by server default


def test_unique_constraints_are_enforced() -> None:
    engine = _engine()
    with engine.connect() as connection:
        _upgrade(connection)
        _insert_sample_rows(connection)
        with pytest.raises(Exception):
            connection.execute(
                text(
                    "INSERT INTO leagues (id, api_league_id, name,"
                    " league_type, country)"
                    " VALUES (2, 39, 'Duplicate', 'League', 'England')"
                )
            )
            connection.commit()
        connection.rollback()


def test_postgresql_offline_sql_creates_full_schema() -> None:
    """Offline (--sql) generation for the PostgreSQL dialect.

    No connection is made; the URL only selects the dialect. Credentials
    are throwaway placeholders required by the config validator.
    """
    env = {
        **os.environ,
        "PYTHON_DOTENV_DISABLED": "1",
        "DATABASE_URL": (
            "postgresql+psycopg://migration_check:placeholder"
            "@127.0.0.1:5432/migration_check"
        ),
        "API_FOOTBALL_KEY": "",
    }
    for var in ("PGHOSTADDR", "PGSERVICE", "PGOPTIONS"):
        env.pop(var, None)
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head", "--sql"],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    sql = result.stdout
    for fragment in (
        "CREATE TABLE leagues",
        "CREATE TABLE teams",
        "CREATE TABLE matches",
        "ADD COLUMN created_at",
        "CREATE INDEX ix_matches_kickoff",
        "CREATE INDEX ix_matches_created_at",
        "FOREIGN KEY(league_id) REFERENCES leagues",
        HEAD_REVISION,
    ):
        assert fragment in sql, f"missing in offline SQL: {fragment}"


def test_drifted_existing_schema_fails_loudly_instead_of_stamping_head() -> None:
    engine = _engine()
    with engine.connect() as connection:
        connection.execute(text("CREATE TABLE leagues (id INTEGER PRIMARY KEY)"))
        connection.execute(text("CREATE TABLE teams (id INTEGER PRIMARY KEY)"))
        connection.execute(
            text("CREATE TABLE matches (id INTEGER PRIMARY KEY)")
        )
        connection.commit()
        # Fails loudly (missing column/index or head-schema validation)
        # rather than stamping head on a drifted schema.
        with pytest.raises(Exception):
            _upgrade(connection)


def test_postgresql_offline_downgrade_sql_emits_ddl() -> None:
    env = {
        **os.environ,
        "PYTHON_DOTENV_DISABLED": "1",
        "DATABASE_URL": (
            "postgresql+psycopg://migration_check:placeholder"
            "@127.0.0.1:5432/migration_check"
        ),
        "API_FOOTBALL_KEY": "",
    }
    for var in ("PGHOSTADDR", "PGSERVICE", "PGOPTIONS"):
        env.pop(var, None)
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "downgrade", "head:base", "--sql"],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    for fragment in (
        "DROP INDEX ix_matches_kickoff",
        "DROP COLUMN created_at",
        "DROP TABLE matches",
        "DROP TABLE leagues",
    ):
        assert fragment in result.stdout, f"missing: {fragment}"
