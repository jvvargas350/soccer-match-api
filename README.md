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

- For local PostgreSQL, use a dedicated development database and role with a
  `postgresql+psycopg://` URL containing the explicit host and database.
  Percent-encode reserved characters in credentials. Put the target in the
  URL itself and leave `PGHOSTADDR` and `PGSERVICE` unset.
- For disposable use, set `DATABASE_URL=sqlite:///:memory:`. A local SQLite
  file can also be selected explicitly with `sqlite:///./soccer_dev.db`.
- Set `API_FOOTBALL_KEY` only when using endpoints that request live data.
  `API_FOOTBALL_BASE_URL` defaults to the API-Football v3 endpoint.

With configuration in place, start the app and open
`http://127.0.0.1:8000/docs`.

```bash
.venv/bin/python -m uvicorn app.main:app --reload
```

## Running Tests

```bash
.venv/bin/python -m pytest -q
```

Pytest configures in-memory SQLite, disables dotenv, and clears the provider
key before collecting tests. The suite blocks SQLAlchemy connections to other
databases, Psycopg connections, and outbound network requests. Use mocks for
provider calls and FastAPI's `TestClient` for in-process requests. Tests need
neither a PostgreSQL server nor an API key.

## Codex Cloud Setup

In a fresh Cloud checkout, if the system Python lacks `ensurepip`, use the
available `uv` executable to create and populate the virtual environment.

```bash
uv --no-cache venv --python 3.13 .venv
uv --no-cache pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python --version
```

If the published environment already has a Python 3.13 virtual environment,
reuse it. Use `.venv/bin/python -m pytest -q` even if the default Cloud shell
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