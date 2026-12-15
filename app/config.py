import os
import re
from ipaddress import IPv6Address
from pathlib import Path
from urllib.parse import parse_qsl, unquote

from dotenv import load_dotenv
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError


_POSTGRES_QUERY_OPTIONS = {
    "application_name", "connect_timeout", "sslmode", "sslrootcert", "sslcert", "sslkey",
}
_POSTGRES_SSL_MODES = {"disable", "allow", "prefer", "require", "verify-ca", "verify-full"}


def check_postgres_environment() -> None:
    # libpq can apply these even when the URL already specifies the target.
    for variable in ("PGHOSTADDR", "PGSERVICE", "PGOPTIONS"):
        if os.getenv(variable):
            raise RuntimeError(f"Unset {variable} when using DATABASE_URL.")


def is_single_tcp_host(host: str) -> bool:
    if re.fullmatch(r"[A-Za-z0-9_.-]+", host):
        return True
    try:
        IPv6Address(host)
    except ValueError:
        return False
    return "%" not in host


def normalize_postgres_url(url: URL, raw_url: str) -> URL:
    check_postgres_environment()
    _, separator, raw_query = raw_url.partition("?")
    try:
        database = unquote(url.database or "", errors="strict")
        query = parse_qsl(raw_query, keep_blank_values=True, strict_parsing=True, errors="strict")
    except ValueError:
        raise RuntimeError("DATABASE_URL has an invalid PostgreSQL database or query.") from None

    if (
        not is_single_tcp_host(url.host or "")
        or not database.strip()
        or not (url.username or "").strip()
        or (url.port is not None and not 1 <= url.port <= 65535)
    ):
        raise RuntimeError(
            "DATABASE_URL must contain a PostgreSQL role, TCP host, and database, "
            "with a valid port if specified."
        )

    options = dict(query)
    if (
        (separator and not query)
        or len(options) != len(query)
        or options != url.query
        or options.keys() - _POSTGRES_QUERY_OPTIONS
        or any(not value.strip() for value in options.values())
        or ("sslmode" in options and options["sslmode"] not in _POSTGRES_SSL_MODES)
        or ("connect_timeout" in options and not re.fullmatch(r"[0-9]{1,9}", options["connect_timeout"]))
    ):
        raise RuntimeError("DATABASE_URL has unsupported or invalid PostgreSQL query options.")

    return url.set(database=database, port=5432 if url.port is None else url.port)


def validate_postgres_credentials(raw_url: str) -> None:
    # Match SQLAlchemy's userinfo boundaries before its permissive UTF-8 decode.
    scheme, _, authority = raw_url.partition("://")
    if scheme != "postgresql+psycopg":
        return

    credentials = re.match(r"([^:/]*)(?::([^@]*))?@", authority)
    if credentials is None:
        return

    try:
        for credential in credentials.groups():
            if credential is not None:
                unquote(credential, errors="strict")
    except UnicodeDecodeError:
        raise RuntimeError("DATABASE_URL has invalid UTF-8 in PostgreSQL credentials.") from None


def resolve_database_url(value: str | None) -> URL:
    if not value or not value.strip():
        raise RuntimeError("DATABASE_URL is required. See .env.example.")
    # Reject control characters before URL decoding or passing values to libpq.
    if re.search(r"[\s\x00-\x1f\x7f]|%(?:[01][0-9a-f]|7f)|%(?![0-9a-f]{2})", value, re.I):
        raise RuntimeError("DATABASE_URL is malformed. See .env.example.")

    validate_postgres_credentials(value)
    try:
        url = make_url(value)
    except (ArgumentError, ValueError):
        raise RuntimeError("DATABASE_URL is malformed. See .env.example.") from None

    if url.drivername == "postgresql+psycopg":
        return normalize_postgres_url(url, value)
    elif url.drivername in {"sqlite", "sqlite+pysqlite"}:
        if (
            any(part is not None for part in (url.host, url.port, url.username, url.password))
            or url.query
        ):
            raise RuntimeError("DATABASE_URL must specify a SQLite path or in-memory database.")
    else:
        raise RuntimeError("DATABASE_URL must use postgresql+psycopg or SQLite.")

    return url


def validate_database_url(value: str | None) -> str:
    resolve_database_url(value)
    assert value is not None
    return value


load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)
DATABASE_URL = os.getenv("DATABASE_URL", "")
DATABASE_ENGINE_URL = resolve_database_url(DATABASE_URL)

API_FOOTBALL_KEY = os.getenv("API_FOOTBALL_KEY")
API_FOOTBALL_BASE_URL = os.getenv(
    "API_FOOTBALL_BASE_URL",
    "https://v3.football.api-sports.io",
)
