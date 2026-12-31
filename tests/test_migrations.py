"""Alembic migration repair tests (issue #3).

These run against isolated in-memory SQLite under the existing pytest
guards. PostgreSQL is validated two ways: offline SQL generation for the
PostgreSQL dialect here, and a planned disposable PostgreSQL service in CI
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
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.schema import CreateTable

import postgres_migration_check

from app.database import Base
import app.db_models  # noqa: F401  (register models on Base.metadata)

REPO_ROOT = Path(__file__).resolve().parents[1]
HEAD_REVISION = "c83e7ad219bf"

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
    assert {"leagues", "teams", "matches", "predictions", "prediction_settlements"} <= set(inspector.get_table_names())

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
        with pytest.raises(IntegrityError, match=r"UNIQUE constraint failed: leagues\.api_league_id"):
            connection.execute(
                text(
                    "INSERT INTO leagues (id, api_league_id, name,"
                    " league_type, country)"
                    " VALUES (2, 39, 'Duplicate', 'League', 'England')"
                )
            )
            connection.commit()
        connection.rollback()
        _assert_head_schema(connection)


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
        "CREATE TABLE predictions", "CREATE TABLE prediction_settlements",
        "CREATE TRIGGER immutable_predictions", "CREATE TRIGGER immutable_prediction_settlements",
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
        with pytest.raises(OperationalError, match="no such column: api_league_id"):
            _upgrade(connection)
        assert connection.scalar(text("SELECT count(*) FROM alembic_version")) == 0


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


@pytest.mark.parametrize("existing_league", [False, True])
def test_original_empty_revision_recovers(existing_league: bool) -> None:
    with _engine().connect() as connection:
        command.stamp(_alembic_config(connection), "1793f2b271e7")
        if existing_league:
            Base.metadata.tables["leagues"].create(connection)
            connection.execute(text(
                "INSERT INTO leagues (api_league_id, name, league_type, country)"
                " VALUES (39, 'Premier League', 'League', 'England')"
            ))
            connection.commit()
        _upgrade(connection)
        _assert_head_schema(connection)
        if existing_league:
            assert connection.scalar(text("SELECT api_league_id FROM leagues")) == 39


@pytest.mark.parametrize(("drift", "message"), [
    ("fixed", "expected current timestamp default"),
    ("short", "undersized string for matches.status"),
    ("nullable", "wrong nullability for matches.created_at"),
    ("default", "missing server default for matches.created_at"),
    ("unique", "ix_matches_status must be non-unique"),
    ("text", "wrong type for matches.kickoff"),
    ("fk", "expected matches.league_id to reference leagues.id"),
    ("bigint", "expected generated primary key for leagues.id"),
    ("without_rowid", "expected generated primary key for leagues.id"),
    ("pk", "expected primary key on leagues.id"),
    ("partial", "no unique enforcement on leagues.api_league_id"),
])
def test_incompatible_adoption_refuses_head(drift: str, message: str) -> None:
    with _engine().connect() as connection:
        for table in Base.metadata.sorted_tables:
            if drift == "text":
                columns = ", ".join(f"{c.name} TEXT" for c in table.columns)
                connection.execute(text(f"CREATE TABLE {table.name} ({columns})"))
                continue
            ddl = str(CreateTable(table).compile(connection))
            if table.name == "matches":
                if drift == "fixed":
                    ddl = ddl.replace("DEFAULT CURRENT_TIMESTAMP", "DEFAULT '2000-01-01'")
                elif drift == "short":
                    ddl = ddl.replace("status VARCHAR(100)", "status VARCHAR(2)")
                elif drift == "nullable":
                    ddl = ddl.replace("DEFAULT CURRENT_TIMESTAMP NOT NULL", "DEFAULT CURRENT_TIMESTAMP")
                elif drift == "default":
                    ddl = ddl.replace("DEFAULT CURRENT_TIMESTAMP", "")
                elif drift == "fk":
                    ddl = ddl.replace("REFERENCES leagues (id)", "REFERENCES teams (id)")
            elif table.name == "leagues" and drift == "bigint":
                ddl = ddl.replace("id INTEGER NOT NULL", "id BIGINT NOT NULL", 1)
            elif table.name == "leagues" and drift == "without_rowid":
                ddl += " WITHOUT ROWID"
            elif table.name == "leagues" and drift == "pk":
                ddl = ddl.replace("PRIMARY KEY (id)", "UNIQUE (id)")
            connection.execute(text(ddl))
        if drift == "unique":
            connection.execute(text("CREATE UNIQUE INDEX ix_matches_status ON matches(status)"))
        elif drift == "partial":
            connection.execute(text(
                "CREATE UNIQUE INDEX ix_leagues_api_league_id ON leagues(api_league_id)"
                " WHERE api_league_id > 0"
            ))
        connection.commit()
        with pytest.raises(RuntimeError, match=message):
            _upgrade(connection)
        connection.rollback()
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) != HEAD_REVISION


@pytest.mark.parametrize("constraint", [True, False])
def test_existing_api_uniqueness_reused(constraint: bool) -> None:
    with _engine().connect() as connection:
        ddl = str(CreateTable(Base.metadata.tables["leagues"]).compile(connection))
        if constraint:
            ddl = ddl.replace("PRIMARY KEY (id)", "PRIMARY KEY (id), UNIQUE (api_league_id)")
        connection.execute(text(ddl))
        if not constraint:
            connection.execute(text("CREATE UNIQUE INDEX custom ON leagues(api_league_id)"))
        connection.commit()
        _upgrade(connection)
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == HEAD_REVISION
        assert all(i["name"] != "ix_leagues_api_league_id"
                   for i in inspect(connection).get_indexes("leagues"))


@pytest.mark.parametrize("url", [
    "postgresql+psycopg://tester@localhost/my_migration_check_backup",
    "postgresql+psycopg://tester@localhost/other?dbname=migration_check",
    "postgresql+psycopg://tester@localhost/migration_check?dbname=other",
    "sqlite:///migration_check?driver=postgresql",
    "postgresql+psycopg2://tester@localhost/migration_check",
    "invalid",
])
def test_postgres_check_rejects_url_before_engine_creation(
    monkeypatch: pytest.MonkeyPatch, url: str
) -> None:
    monkeypatch.setenv("MIGRATION_CHECK_DISPOSABLE", "1")
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setattr("app.database.create_database_engine",
                        lambda: pytest.fail("unexpected engine creation"))
    assert postgres_migration_check.main() == 2


def test_postgres_check_rejects_wrong_connected_database(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from unittest.mock import MagicMock

    monkeypatch.setenv("MIGRATION_CHECK_DISPOSABLE", "1")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://tester@localhost/migration_check")
    engine = MagicMock()
    from app.config import resolve_database_url
    engine.url = resolve_database_url(os.environ["DATABASE_URL"])
    connection = engine.connect.return_value.__enter__.return_value
    connection.scalar.return_value = "other"
    monkeypatch.setattr("app.database.create_database_engine", lambda: engine)
    monkeypatch.setattr(command, "upgrade", lambda *_: pytest.fail("unexpected upgrade"))
    assert postgres_migration_check.main() == 2
    assert str(connection.scalar.call_args.args[0]) == "SELECT current_database()"
    connection.execute.assert_not_called()


def test_postgres_check_refuses_stale_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    from unittest.mock import MagicMock
    from app.config import resolve_database_url

    monkeypatch.setenv("MIGRATION_CHECK_DISPOSABLE", "1")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://tester@localhost/migration_check")
    engine = MagicMock()
    engine.url = resolve_database_url("postgresql+psycopg://tester@other/migration_check")
    monkeypatch.setattr("app.database.create_database_engine", lambda: engine)
    assert postgres_migration_check.main() == 2
    engine.connect.assert_not_called()


@pytest.mark.parametrize("object_name", ["child", "audit_trigger", "_alembic_tmp_matches"])
def test_refuse_unsafe_rebuild(object_name: str) -> None:
    with _engine().connect() as connection:
        connection.exec_driver_sql("PRAGMA foreign_keys=ON")
        connection.commit()
        _upgrade(connection, "1793f2b271e7")
        _insert_sample_rows(connection)
        if object_name == "audit_trigger":
            connection.exec_driver_sql(
                "CREATE TRIGGER audit_trigger AFTER INSERT ON matches BEGIN SELECT 1; END"
            )
        else:
            fk = " REFERENCES Matches(id) ON DELETE CASCADE" if object_name == "child" else ""
            connection.exec_driver_sql(f"CREATE TABLE {object_name}(id INTEGER{fk})")
            connection.exec_driver_sql(f"INSERT INTO {object_name} VALUES (1)")
        connection.commit()
        with pytest.raises(RuntimeError, match=object_name):
            _upgrade(connection)
        connection.rollback()
        assert connection.scalar(text("PRAGMA foreign_keys")) == 1
        assert connection.scalar(text("SELECT id FROM matches")) == 1
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "1793f2b271e7"
        assert connection.scalar(text("SELECT name FROM sqlite_schema WHERE name=:name"),
                                 {"name": object_name}) == object_name
        if object_name != "audit_trigger":
            assert connection.scalar(text(f"SELECT id FROM {object_name}")) == 1


def test_failed_batch_rolls_back_and_retries() -> None:
    from sqlalchemy import event, Connection

    def fail_rename(conn: Connection, cursor: object, statement: str, *args: object) -> None:
        if "RENAME TO matches" in statement:
            raise RuntimeError("simulated rename failure")

    with _engine().connect() as connection:
        _upgrade(connection, "1793f2b271e7")
        _insert_sample_rows(connection)
        event.listen(connection, "before_cursor_execute", fail_rename)
        with pytest.raises(RuntimeError, match="simulated rename failure"):
            _upgrade(connection)
        connection.rollback()
        event.remove(connection, "before_cursor_execute", fail_rename)
        assert "_alembic_tmp_matches" not in inspect(connection).get_table_names()
        assert connection.scalar(text("SELECT id FROM matches")) == 1
        connection.commit()
        _upgrade(connection)
        _assert_head_schema(connection)
        assert connection.scalar(text("SELECT id FROM matches")) == 1


@pytest.mark.parametrize("gap", ["", "\n", "\t"])
def test_partial_unique_catalog_check(gap: str) -> None:
    from migrations.uniqueness import has_full_unique

    with _engine().connect() as connection:
        connection.exec_driver_sql("CREATE TABLE x(a INTEGER)")
        connection.exec_driver_sql(f"CREATE UNIQUE INDEX idx ON x(a){gap}WHERE a > 0;")
        assert not has_full_unique(inspect(connection), "x", "a")


def test_partial_filter_index_refused() -> None:
    with _engine().connect() as connection:
        _upgrade(connection, "7e4e95f8fce2")
        connection.exec_driver_sql(
            "CREATE INDEX ix_matches_status ON matches(status) WHERE status = 'FT'"
        )
        connection.commit()
        with pytest.raises(RuntimeError, match="ix_matches_status must be unconditional"):
            _upgrade(connection)


def test_stamped_head_audit_detects_drift_without_repair() -> None:
    from alembic.script import ScriptDirectory

    with _engine().connect() as connection:
        _upgrade(connection)
        scripts = ScriptDirectory.from_config(Config(str(REPO_ROOT / "alembic.ini")))
        revision = scripts.get_revision("f3b2945a5feb")
        revision.module.validate_schema(connection)
        connection.exec_driver_sql("DROP INDEX ix_matches_status")
        connection.commit()
        _upgrade(connection)
        with pytest.raises(RuntimeError, match="ix_matches_status missing"):
            revision.module.validate_schema(connection)
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == HEAD_REVISION


def test_batch_cannot_promote_partial_filter_to_full_index() -> None:
    from sqlalchemy.exc import SAWarning

    with _engine().connect() as connection:
        _upgrade(connection, "1793f2b271e7")
        connection.exec_driver_sql(
            "CREATE INDEX ix_matches_status ON matches(status)WHERE status = 'FT'"
        )
        connection.commit()
        with pytest.warns(SAWarning, match="Failed to look up filter predicate"):
            with pytest.raises(RuntimeError, match="ix_matches_status"):
                _upgrade(connection)
        connection.rollback()
        assert connection.scalar(text(
            "SELECT partial FROM pragma_index_list('matches') WHERE name='ix_matches_status'"
        )) == 1


@pytest.mark.parametrize("definition", [
    "(lower(venue))",
    "(venue) WHERE venue IS NOT NULL",
    "(venue COLLATE NOCASE)",
    "(venue DESC)",
])
@pytest.mark.filterwarnings("ignore:Skipped unsupported reflection of expression-based index")
def test_rebuild_refuses_unsupported_index_without_changes(definition: str) -> None:
    with _engine().connect() as connection:
        _upgrade(connection, "1793f2b271e7")
        _insert_sample_rows(connection)
        connection.exec_driver_sql(f"CREATE UNIQUE INDEX custom ON matches{definition}")
        connection.commit()
        schema = "SELECT * FROM sqlite_schema ORDER BY name"
        before = connection.exec_driver_sql(schema).all()
        rows = connection.exec_driver_sql("SELECT * FROM matches").all()
        connection.commit()

        with pytest.raises(RuntimeError, match="Cannot preserve indexes.*custom"):
            _upgrade(connection)
        connection.rollback()
        assert connection.exec_driver_sql(schema).all() == before
        assert connection.exec_driver_sql("SELECT * FROM matches").all() == rows
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "1793f2b271e7"
