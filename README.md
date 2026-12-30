# Soccer Match API

A REST API built with FastAPI that retrieves and processes real-world soccer match data using API-Football.

## Features

- Retrieve soccer matches for today
- Retrieve matches for a specific date
- Process external API data into a clean response format
- Validate responses using Pydantic models
- Make asynchronous HTTP requests using HTTPX
- Securely manage the API key using environment variables

## Tech Stack

- Python 3.13
- FastAPI
- Pydantic
- HTTPX
- Uvicorn
- API-Football

## API Endpoints

### Get Today's Matches

```text
GET /matches/today
```

### Get Matches by Date

```text
GET /matches/date/{match_date}
```

Example:

```text
GET /matches/date/2026-09-15
```

## Running the Project Locally

From the repository root, create a virtual environment with Python 3.13. The
`.python-version` file selects that series for compatible version managers and
GitHub Actions. If you already have a Python 3.13 virtual environment, reuse it.

```bash
python3.13 -m venv .venv
.venv/bin/python --version
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
```

Set `DATABASE_URL` in the environment or in the repository-root `.env` before
starting the app or running Alembic. Environment variables take precedence.
Set `PYTHON_DOTENV_DISABLED=1` to skip dotenv loading. Keep secrets in an
ignored local file or a secret manager. The tracked `.env.example` contains
only example settings.

If you previously relied on the implicit localhost defaults, copy the template
to `.env` and set `DATABASE_URL` for your existing development role and database.
Use a dedicated local development database. This change does not create a role,
database, or tables.

- For disposable use, set `DATABASE_URL=sqlite:///:memory:`. A local SQLite
  file can also be selected explicitly with `sqlite:///./soccer_dev.db`.
- Set `API_FOOTBALL_KEY` only when using endpoints that request live data.
  `API_FOOTBALL_BASE_URL` defaults to the API-Football v3 endpoint.

### PostgreSQL URL and environment settings

Use `postgresql+psycopg://ROLE@HOST:PORT/DATABASE`. A password can be supplied
as `ROLE:PASSWORD` in the authority or through libpq credentials such as
`PGPASSFILE`. Percent-encode reserved characters in credentials and database
names. The role, one TCP host, and database are required. Omit the port to
use 5432, or specify it explicitly for a different local port. IPv6 addresses
use brackets. Unix socket URLs, multiple hosts, and query overrides for target
or role are unsupported.

Supported query options are `application_name`, `connect_timeout` (whole seconds),
`sslmode` (a libpq SSL mode), `sslrootcert`, `sslcert`, and `sslkey`. Use a single
nonempty value for each option. For example, append `?sslmode=verify-full` to
select the TLS policy explicitly. Unset `PGHOSTADDR`, `PGSERVICE`, and `PGOPTIONS` before running the app or
Alembic. The first two can redirect the connection. `PGOPTIONS` can change
the session role. `PGSERVICEFILE` has
no effect without a service. `PGHOST`, `PGPORT`, `PGDATABASE`, and `PGUSER` cannot
override the explicit connection parameters. Other libpq environment defaults
can still supply credentials, TLS and authentication settings, or session
defaults when no explicit equivalent is supplied. Use a controlled application
environment and set the required TLS options explicitly.

With configuration in place, start the app and open
`http://127.0.0.1:8000/docs`.

```bash
.venv/bin/python -m uvicorn app.main:app --reload
```

## Database Migrations

Schema changes are managed with Alembic. With `DATABASE_URL` configured
(see above), initialize or upgrade a database with:

```bash
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m alembic current
```

The migration chain is `1793f2b271e7` (initial leagues/teams/matches
schema) → `7e4e95f8fce2` (`matches.created_at`) → `f3b2945a5feb`
(match filtering indexes). Upgrades are guarded: re-running
`upgrade head` is a no-op, and objects that already exist are not
recreated.

### Adopting an existing database

If a database was created outside Alembic (for example by SQLAlchemy
`create_all`) and has no `alembic_version` table, back it up first, verify
its schema matches the models, then either:

- run `alembic upgrade head` — the guarded migrations adopt the existing
  tables without dropping data and record the head revision. The guards
  check object names only and do not reconcile schema; the final
  migration validates the expected tables, columns, indexes, and unique
  enforcement and fails loudly instead of stamping head if the adopted
  schema has drifted; or
- if the schema already matches head exactly, record that state without
  running DDL: `alembic stamp head`.

If the schema only matches an earlier revision (for example it has no
`matches.created_at`), stamp that revision instead
(`alembic stamp 1793f2b271e7`) and then run `alembic upgrade head`.

### Recovery procedures

- **Always back up before migrating** a database you care about
  (`pg_dump` for PostgreSQL). Migrations preserve existing records, but a
  backup is the only guaranteed recovery path.
- If an upgrade fails midway, PostgreSQL rolls back the migration
  transaction, leaving the database at the previous revision. SQLite DDL
  is non-transactional, so a failed upgrade can leave partial DDL with
  the version at the last completed revision. Either way: fix the cause
  and re-run `alembic upgrade head`; do not edit `alembic_version` by
  hand.
- `alembic downgrade` is destructive at every step: downgrading past
  `7e4e95f8fce2` drops `matches.created_at` and its data, and past
  `1793f2b271e7` drops the application tables. After adoption, downgrade
  also drops adopted objects Alembic never created. Only run it against
  disposable databases, or after a verified backup with explicit
  approval.
- Preview the SQL without connecting:
  `alembic upgrade head --sql`. Offline SQL assumes a fresh database;
  it is not a preview of what would run against an existing one.

Migration behavior is covered by `tests/test_migrations.py` (isolated
SQLite plus offline PostgreSQL SQL) and, in CI, by the
`postgres-migrations` job, which upgrades a disposable PostgreSQL service
to head via `tests/postgres_migration_check.py`.

## Running Tests

```bash
.venv/bin/python -m pytest -q
```

Pytest sets in-memory SQLite and clears the provider configuration before
collection. Its Python guards cover SQLAlchemy, Psycopg's public connection
APIs, the default HTTPX transports, and common Python socket operations.
Use HTTPX mock transports and FastAPI's in-process `TestClient`. Native libpq
entry points, other native extensions, and subprocesses can operate outside
Python-level guards.

On Windows PowerShell, run `& .\.venv\Scripts\python.exe -m pytest -q` with
Python 3.13. Windows CI clears PostgreSQL environment settings and uses
in-memory SQLite with dotenv disabled and no provider key. Windows asyncio
uses a private loopback socket pair to wake the Proactor event loop. The
guard allows only CPython's socket-pair helper to make that connection.
Direct loopback connections remain blocked. Windows uses Python safeguards
only. Use the Linux Docker job for OS-level network isolation.

Linux CI builds dependencies before running tests in a non-root Docker container
with `--network none`, no host mounts, and dropped capabilities. A preflight
check confirms that the container has only loopback and exercises native
libpq connection entry points against a reserved test address before pytest
loads. Run the same boundary locally with Docker.

```bash
docker build --build-arg "PYTHON_VERSION=$(cat .python-version)" \
  --file tests/Dockerfile --tag soccer-match-api-tests .
docker run --rm --network none --cap-drop ALL \
  --security-opt no-new-privileges soccer-match-api-tests
```

## Codex Cloud Setup

In a fresh Cloud checkout, if the system Python lacks `ensurepip`, use the
available `uv` executable to create and populate the virtual environment.

```bash
uv --no-cache venv --python 3.13 .venv
uv --no-cache pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python --version
```

If the published environment already has a Python 3.13 virtual environment,
reuse it. If `.venv/bin/python -m pip` reports `No module named pip`, use the
`uv pip install --python .venv/bin/python` command above. Use
`.venv/bin/python -m pytest -q` even if the default Cloud shell
resolves `python` to another version.

For Cloud app runs, set `DATABASE_URL=sqlite:///:memory:` and
`PYTHON_DOTENV_DISABLED=1` in the environment configuration. Leave
`API_FOOTBALL_KEY` empty for offline QA. Publish any saved environment changes
and verify the interpreter and test command in a fresh session. The test suite
sets its own isolated configuration independently of these app settings.

## Planned Improvements

- Team and league endpoints
- PostgreSQL database
- SQLAlchemy ORM
- Automated testing with pytest
- Docker containerization
- Redis caching
- AWS deployment