# Soccer Match API

A REST API built with FastAPI that retrieves and processes real-world soccer match data using API-Football.

## Features

- Retrieve soccer matches for today
- Retrieve matches for a specific date
- Process external API data into a clean response format
- Validate responses using Pydantic models
- Make asynchronous HTTP requests using HTTPX
- Securely manage the API key using environment variables
- Store immutable, content-hashed match predictions with separate settlement
  grading (log loss and Brier score); see
  [docs/predictions.md](docs/predictions.md) and
  [ADR 0003](docs/adr/0003-immutable-predictions.md)
- Protect data endpoints with a shared `X-API-Key` (see
  [Access controls](#access-controls)): production fails closed when the key
  is missing or too short, while development without a configured key
  permits anonymous access; bind only to loopback in that case

## Tech Stack

- Python 3.13
- FastAPI
- Pydantic
- HTTPX
- Uvicorn
- API-Football

## Access controls

Keep the API private until a public release review. `GET` and `HEAD` on
`/` and `/health` are always public. In development, Swagger UI (`/docs`),
its OAuth redirect, ReDoc (`/redoc`) and `/openapi.json` are public even
with a configured key. Send the shared client key
in the `X-API-Key` header over HTTPS for all of the following:

- Provider reads under `/matches`, `/teams`, `/leagues` and `/players`.
- Database writes via `POST /matches/{fixture_id}/save`,
  `POST /teams/{team_id}/save` and `POST /leagues/{league_id}/save`.
- Database reads via `GET /saved/matches` and `GET /saved/matches/{fixture_id}`.
- Immutable predictions via `POST/GET /predictions` and
  `POST /predictions/{id}/settlement` (see `docs/predictions.md`).

Set environment variables before starting the process. For a private shell
session, generate a fresh key without printing it:

```bash
export APP_ENV=production
export APP_API_KEY="$(python3.13 -c 'import secrets; print(secrets.token_urlsafe(32))')"
```

- `APP_ENV` defaults to `development`. Only `development` (case-insensitive,
  ignoring surrounding whitespace) enables development mode. All other
  explicit values, including blank values and typos, use production rules.
- The server trims surrounding whitespace from `APP_API_KEY` at startup.
  Send the trimmed value. With an absent, empty or whitespace-only key,
  development logs a warning and permits anonymous access. Bind only to
  loopback. A configured key is enforced in every environment.
- Set `APP_ENV=production` explicitly on every production worker. Missing,
  empty or shorter-than-16-character keys (excluding surrounding whitespace)
  cause protected requests to return 503 before provider or database work.
  Health remains available, so check a protected route for readiness too.
  Production disables `/docs`, `/redoc` and `/openapi.json`.
- Missing and incorrect client keys receive the same 401. Keep
  `API_FOOTBALL_KEY` separate and server-side. Redact both key headers in
  proxy and tracing logs. Never put keys in URLs or source control.
- Store the generated value in a secret manager. To rotate, distribute the
  replacement securely to trusted clients, update the server secret and
  restart all workers in coordination with the client switch. Each worker
  accepts one key. Replace compromised keys immediately.
- IDs must be between 1 and 2,147,483,647 inclusive. Dates and seasons span 2000 through 2100.
  Saved matches accept limits of 1–100, offsets of 0–100,000 and status
  filters of 1–100 characters. The offset cap bounds deep scans.

A shared key gives every holder read and write access. Before public release,
review per-client permissions, OAuth for delegated access and rate limits
to protect the provider quota.

### Infrastructure review

- The Windows CI job limits permissions to `contents: read` and disables
  persisted checkout credentials. Apply both settings to the Linux job,
  which inherits repository defaults. Pin actions to reviewed commit SHAs.
- PostgreSQL URL validation allows weaker TLS modes. For remote connections
  explicitly set `sslmode=verify-full` with a trusted CA and matching hostname.
  Use a least-privilege runtime role and separate migration credentials.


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

For local development, start the app and open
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
(match filtering indexes) → `c83e7ad219bf` (immutable predictions). Upgrades are guarded: re-running
`upgrade head` is a no-op, and objects that already exist are not
recreated.

### Adopting an existing database

If a database was created outside Alembic (for example by SQLAlchemy
`create_all`) and has no `alembic_version` table, back it up first, verify
its schema matches the models, and check for duplicate `api_league_id`,
`api_team_id`, and `api_fixture_id` values in their respective tables.
Resolve duplicates before adoption or unique index creation will fail.
Then choose one of these paths.

- Run `alembic upgrade head` to adopt the tables and preserve their data.
  The final migration checks column types and nullability, primary and
  foreign keys, the timestamp default, filtering indexes, and API ID
  uniqueness. If validation fails, Alembic leaves head unrecorded.
- If the schema already matches head exactly, use `alembic stamp head`.
  This skips both DDL and validation.

If the schema only matches an earlier revision (for example it has no
`matches.created_at`), stamp that revision instead
(`alembic stamp 1793f2b271e7`) and then run `alembic upgrade head`.

### Audit databases already at head

Alembic skips repaired revisions already recorded in the version table.
If the database reports `c83e7ad219bf`, running `alembic upgrade head`
will **not** repeat validation. From the repository root, point
`DATABASE_URL` at an isolated restored copy and run this read-only audit
with the project environment active.

```bash
python - <<'PYTHON'
from alembic.config import Config
from alembic.script import ScriptDirectory
from app.database import create_database_engine

scripts = ScriptDirectory.from_config(Config("alembic.ini"))
revision = scripts.get_revision("f3b2945a5feb")
with create_database_engine().connect() as connection:
    revision.module.validate_schema(connection)
print("Schema validation passed")
PYTHON
```

A validation error lists discrepancies. Review them and test a separate
repair on the copy before applying any approved changes. The audit checks
the migration's schema requirements and leaves the version unchanged.

### Recovery procedures

- SQLite rebuilds of `matches` stop if a foreign key references it, a trigger
  is attached, or `_alembic_tmp_matches` exists. Preserve the database and
  inspect both tables before deciding how to recover. For custom dependencies,
  test a separate migration on a restored copy that preserves child rows and
  recreates triggers. Compare row counts and keys, run `PRAGMA foreign_key_check`,
  and verify trigger behavior before proceeding. Keep foreign keys enabled.


- If the original empty revision `1793f2b271e7` is already recorded, run
  `alembic upgrade head` online after backing up. The next revision creates
  missing initial tables and API ID indexes before adding `created_at`.
  Existing rows are preserved even if only some tables exist. No restamp
  is needed.

- **Always back up before migrating** a database you care about
  (`pg_dump` for PostgreSQL). Migrations preserve existing records, but a
  backup is the only guaranteed recovery path.
- If an upgrade fails midway, PostgreSQL rolls back the migration
  transaction, leaving the database at the previous revision. The SQLite `matches` rebuild explicitly starts a transaction if needed.
  Other SQLite DDL can still leave partial changes with
  the version at the last completed revision. Either way: fix the cause
  and re-run `alembic upgrade head`; do not edit `alembic_version` by
  hand.
- `alembic downgrade` is destructive at every step: downgrading past
  `7e4e95f8fce2` drops `matches.created_at` and its data, and past
  `1793f2b271e7` drops the application tables. After adoption, downgrade
  also drops adopted objects Alembic never created. Reserve downgrade for disposable
  development databases. Back up first and obtain explicit approval
  before any destructive migration.
- Preview the SQL without connecting:
  `alembic upgrade head --sql`. Offline SQL assumes a fresh database;
  it is not a preview of what would run against an existing one.

Migration behavior is covered by `tests/test_migrations.py` (isolated
SQLite plus offline PostgreSQL SQL). The `postgres-migrations` CI job
is being added. Its standalone check, `tests/postgres_migration_check.py`,
requires `MIGRATION_CHECK_DISPOSABLE=1` and a disposable PostgreSQL database
named `migration_check` with permission to create a schema. It inserts related
rows at the initial revision, checks the upgrade and timestamp backfill,
then rolls back the test schema and data.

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

## Project docs

- `AGENTS.md`: 19-role agent roster (specialist implementers plus QA,
  Security, and other reviewers, each with test ownership) and engineering
  practices (SOLID, DORA/SRE, ML).
- `docs/agent-log.md`: prompt/agent log recording the role, outcome, and
  tests for each agent task.
- `docs/operations.md`: proposed SLOs, release/rollback checklist, DORA
  baseline, postmortem template.
- `docs/predictions.md`: immutable predictions design, hashing, grading
  (decision record: [ADR 0003](docs/adr/0003-immutable-predictions.md)).
- `docs/data-rights-and-ml.md`: data-source rights gate, ML reproducibility
  and leakage controls, model card template.
- `docs/adr/`: architecture decision records.

## Planned Improvements

Tracked as GitHub issues; highlights:

- Response caching and provider quota management (#8)
- Readiness endpoint, structured logging, operational monitoring (#10)
- External API client refactor (#5) and atomic persistence (#18)
- Load testing and PostgreSQL benchmarks (#11)
- Historical data pipeline and AI analysis pilot (#12)