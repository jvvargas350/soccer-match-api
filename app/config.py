import os
import re
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError


_POSTGRES_TARGET_OPTIONS = {"host", "hostaddr", "port", "dbname", "service", "servicefile"}


def validate_database_url(value: str | None) -> str:
    if not value or not value.strip():
        raise RuntimeError("DATABASE_URL is required. See .env.example.")
    # Reject control characters before URL decoding or passing values to libpq.
    if re.search(r"[\s\x00-\x1f\x7f]|%(?:[01][0-9a-f]|7f)|%(?![0-9a-f]{2})", value, re.I):
        raise RuntimeError("DATABASE_URL is malformed. See .env.example.")

    try:
        url = make_url(value)
    except (ArgumentError, ValueError):
        raise RuntimeError("DATABASE_URL is malformed. See .env.example.") from None

    if url.drivername == "postgresql+psycopg":
        if (
            not url.host
            or not url.database
            or (url.port is not None and not 1 <= url.port <= 65535)
            or _POSTGRES_TARGET_OPTIONS.intersection(url.query)
        ):
            raise RuntimeError(
                "DATABASE_URL must specify a PostgreSQL host and database in the URL."
            )
        if os.getenv("PGHOSTADDR") or os.getenv("PGSERVICE"):
            raise RuntimeError("Unset PGHOSTADDR and PGSERVICE when using DATABASE_URL.")
    elif url.drivername in {"sqlite", "sqlite+pysqlite"}:
        if (
            any(part is not None for part in (url.host, url.port, url.username, url.password))
            or url.query
        ):
            raise RuntimeError("DATABASE_URL must specify a SQLite path or in-memory database.")
    else:
        raise RuntimeError("DATABASE_URL must use postgresql+psycopg or SQLite.")

    return value


load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)
DATABASE_URL = validate_database_url(os.getenv("DATABASE_URL"))

API_FOOTBALL_KEY = os.getenv("API_FOOTBALL_KEY")
API_FOOTBALL_BASE_URL = os.getenv(
    "API_FOOTBALL_BASE_URL",
    "https://v3.football.api-sports.io",
)
