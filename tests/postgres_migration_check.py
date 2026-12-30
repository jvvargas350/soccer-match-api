"""Disposable-PostgreSQL migration check (issue #3).

Run directly, not via pytest (the pytest guards intentionally block
PostgreSQL). Point DATABASE_URL at a disposable PostgreSQL database --
the CI postgres-migrations job uses a throwaway service container.
Never point this at a personal or production database: it inserts sample
rows and re-runs migrations.

Usage:
    DATABASE_URL=postgresql+psycopg://... \\
        python tests/postgres_migration_check.py
"""

import os
import sys
from pathlib import Path

# Never let a repo .env point this script at a real database.
os.environ.setdefault("PYTHON_DOTENV_DISABLED", "1")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

if os.environ.get("MIGRATION_CHECK_DISPOSABLE") != "1":
    print(
        "Refusing to run: set MIGRATION_CHECK_DISPOSABLE=1 to confirm "
        "DATABASE_URL points at a disposable PostgreSQL database."
    )
    raise SystemExit(2)
_url = os.environ.get("DATABASE_URL", "")
if "postgresql" not in _url or "migration_check" not in _url:
    print(
        "DATABASE_URL must point at a disposable PostgreSQL database "
        "named migration_check."
    )
    raise SystemExit(2)


from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy import inspect, text  # noqa: E402

from app.database import create_database_engine  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
HEAD_REVISION = "f3b2945a5feb"


def main() -> int:
    url = os.environ.get("DATABASE_URL", "")
    if "postgresql" not in url or "migration_check" not in url:
        print(
            "DATABASE_URL must point at a disposable PostgreSQL database "
            "named migration_check."
        )
        return 2

    engine = create_database_engine()
    config = Config(str(REPO_ROOT / "alembic.ini"))

    with engine.connect() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
        connection.commit()

        inspector = inspect(connection)
        tables = set(inspector.get_table_names())
        assert {"leagues", "teams", "matches"} <= tables, tables
        match_columns = {
            column["name"] for column in inspector.get_columns("matches")
        }
        assert "created_at" in match_columns
        index_names = {
            index["name"]
            for table in ("leagues", "teams", "matches")
            for index in inspector.get_indexes(table)
        }
        for expected in (
            "ix_matches_kickoff",
            "ix_matches_created_at",
            "ix_matches_status",
            "ix_matches_league_id",
            "ix_matches_home_team_id",
            "ix_matches_away_team_id",
        ):
            assert expected in index_names, expected
        version = connection.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()
        assert version == HEAD_REVISION, version

        connection.execute(
            text(
                "INSERT INTO leagues (api_league_id, name, league_type,"
                " country) VALUES (39, 'Premier League', 'League',"
                " 'England') ON CONFLICT (api_league_id) DO NOTHING"
            )
        )
        connection.commit()

        # Repeated upgrade must be a no-op and preserve data.
        command.upgrade(config, "head")
        connection.commit()
        count = connection.execute(
            text("SELECT COUNT(*) FROM leagues WHERE api_league_id = 39")
        ).scalar_one()
        assert count == 1, count

    print("PostgreSQL migration check passed: fresh upgrade to head, "
          "schema/indexes verified, re-upgrade idempotent, data preserved.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
