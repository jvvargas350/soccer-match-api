import os
import runpy
import subprocess
import sys
import traceback
from pathlib import Path

import pytest

from app import config, database


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "   ",
        "not-a-url",
        "postgresql+psycopg://db:not-a-port/app",
        "postgresql+psycopg://db:65536/app",
        "postgresql+psycopg:///app",
        "postgresql+psycopg://db",
        "postgresql+psycopg://db/app?hostaddr=192.0.2.10",
        "postgresql+psycopg://db/app?service=other",
        "postgresql+psycopg://user:invalid%zz@db/app",
        "postgresql+psycopg://user:fake%00suffix@db/app",
        "mysql://db/app",
        "sqlite://db/app",
        "sqlite:///file:app.db?uri=true",
    ],
)
def test_rejects_missing_malformed_or_unsafe_database_url(value: str | None) -> None:
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        config.validate_database_url(value)


@pytest.mark.parametrize(
    "value",
    [
        "postgresql+psycopg://soccer_dev@localhost:5432/soccer_dev",
        "postgresql+psycopg://user:fake%40password@db/app?sslmode=require",
        "sqlite:///:memory:",
        "sqlite:///./soccer_dev.db",
    ],
)
def test_accepts_explicit_supported_urls(value: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PGHOSTADDR", raising=False)
    monkeypatch.delenv("PGSERVICE", raising=False)
    monkeypatch.delenv("PGOPTIONS", raising=False)
    assert config.validate_database_url(value) == value


@pytest.mark.parametrize("variable", ["PGHOSTADDR", "PGSERVICE", "PGOPTIONS"])
def test_rejects_ambient_libpq_target_overrides(
    variable: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(variable, "unexpected")
    with pytest.raises(RuntimeError, match=variable) as error:
        config.validate_database_url("postgresql+psycopg://db/app")
    assert "unexpected" not in str(error.value)


@pytest.mark.parametrize("value", [None, "postgresql+psycopg://user:fake-secret@db:bad/app"])
def test_application_import_fails_without_safe_configuration(value: str | None) -> None:
    env = dict(os.environ)
    env.pop("DATABASE_URL", None)
    if value is not None:
        env["DATABASE_URL"] = value

    result = subprocess.run(
        [sys.executable, "-c", "import app.main"],
        cwd=Path(__file__).resolve().parents[1],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )

    assert result.returncode != 0
    assert "RuntimeError: DATABASE_URL" in result.stderr
    assert "fake-secret" not in result.stderr


def test_dotenv_is_project_local_and_environment_takes_precedence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = tmp_path / "project"
    module = project / "app" / "config.py"
    module.parent.mkdir(parents=True)
    module.write_bytes(Path(config.__file__).read_bytes())
    (tmp_path / ".env").write_text("DATABASE_URL=sqlite:///outside.db\n")
    (project / ".env").write_text("DATABASE_URL=sqlite:///local.db\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("DATABASE_URL")
    monkeypatch.delenv("PYTHON_DOTENV_DISABLED")

    assert runpy.run_path(str(module))["DATABASE_URL"] == "sqlite:///local.db"

    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    assert runpy.run_path(str(module))["DATABASE_URL"] == "sqlite:///:memory:"

    monkeypatch.delenv("DATABASE_URL")
    monkeypatch.setenv("PYTHON_DOTENV_DISABLED", "1")
    with pytest.raises(RuntimeError, match="DATABASE_URL is required"):
        runpy.run_path(str(module))


@pytest.mark.parametrize(
    ("authority", "expected_port"),
    [("db.example", "5432"), ("[2001:db8::1]:5441", "5441")],
)
def test_effective_postgres_driver_parameters(
    authority: str, expected_port: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from psycopg.conninfo import conninfo_to_dict, make_conninfo

    monkeypatch.delenv("PGHOSTADDR", raising=False)
    monkeypatch.delenv("PGSERVICE", raising=False)
    monkeypatch.delenv("PGOPTIONS", raising=False)
    monkeypatch.setenv("PGHOST", "different.invalid")
    monkeypatch.setenv("PGPORT", "5999")
    monkeypatch.setenv("PGDATABASE", "different_db")
    monkeypatch.setenv("PGUSER", "different_role")
    url = config.resolve_database_url(
        f"postgresql+psycopg://dev%40role:synthetic%25value@{authority}"
        "/local%20soccer?sslmode=verify-full&connect_timeout=5"
    )
    monkeypatch.setattr(database, "DATABASE_ENGINE_URL", url)
    engine = database.create_database_engine()
    args, kwargs = engine.dialect.create_connect_args(engine.url)
    kwargs.pop("context")  # Psycopg adapter context is not a libpq connection option.
    assert conninfo_to_dict(make_conninfo(*args, **kwargs)) == {
        "host": "db.example" if expected_port == "5432" else "2001:db8::1",
        "port": expected_port,
        "dbname": "local soccer",
        "user": "dev@role",
        "password": "synthetic%value",
        "sslmode": "verify-full",
        "connect_timeout": "5",
    }


@pytest.mark.parametrize(
    "url_tail",
    [
        "role@db/%20%20",
        "role@db/%E2%80%83",
        "role@db/%FF",
        "db/app",
        "role@db,other/app",
        "role@db/app?host=",
        "role@db/app?%68ost=",
        "role@db/app?port=5666",
        "role@db/app?dbname=other",
        "role@db/app?user=other",
        "role@db/app?options=-c+role%3Dother",
        "role@db/app?unknown=ignored",
        "role@db/app?sslmode=",
        "role@db/app?sslmode=invalid",
        "role@db/app?sslmode=require&sslmode=disable",
        "role@db/app?connect_timeout=-1",
    ],
)
def test_rejects_ambiguous_postgres_configuration(
    url_tail: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("PGHOSTADDR", raising=False)
    monkeypatch.delenv("PGSERVICE", raising=False)
    monkeypatch.delenv("PGOPTIONS", raising=False)
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        config.resolve_database_url(f"postgresql+psycopg://{url_tail}")


def test_postgres_query_validation_error_does_not_reveal_password(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("PGHOSTADDR", raising=False)
    monkeypatch.delenv("PGSERVICE", raising=False)
    monkeypatch.delenv("PGOPTIONS", raising=False)
    with pytest.raises(RuntimeError, match="query options") as error:
        config.resolve_database_url("postgresql+psycopg://role:dummy-secret@db/app?host=")
    assert "dummy-secret" not in str(error.value)


@pytest.mark.parametrize("variable", ["PGHOSTADDR", "PGSERVICE", "PGOPTIONS"])
def test_engine_rechecks_libpq_target_overrides_before_connect(
    variable: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("PGHOSTADDR", raising=False)
    monkeypatch.delenv("PGSERVICE", raising=False)
    monkeypatch.delenv("PGOPTIONS", raising=False)
    url = config.resolve_database_url("postgresql+psycopg://role@db.example/app")
    monkeypatch.setattr(database, "DATABASE_ENGINE_URL", url)
    engine = database.create_database_engine()
    args, kwargs = engine.dialect.create_connect_args(engine.url)
    monkeypatch.setenv(variable, "synthetic-override")

    # Invoke the engine's listener without going through the suite-wide database guard.
    listener = next(
        listener for listener in engine.dialect.dispatch.do_connect
        if listener is database._check_postgres_connection
    )
    with pytest.raises(RuntimeError, match=variable):
        listener(engine.dialect, None, args, kwargs)


@pytest.mark.parametrize(
    ("username", "password", "message"),
    [
        ("qa%FF", "synthetic-password", "invalid UTF-8"),
        ("qa%C3", "synthetic-password", "invalid UTF-8"),
        ("synthetic-role", "qa%FF", "invalid UTF-8"),
        ("synthetic-role", "qa%C3", "invalid UTF-8"),
        ("qa%XZ", "synthetic-password", "malformed"),
        ("synthetic-role", "qa%2", "malformed"),
    ],
)
def test_invalid_postgres_credential_encoding_is_redacted(
    username: str, password: str, message: str
) -> None:
    url = f"postgresql+psycopg://{username}:{password}@db.example:5432/app?sslmode=require"
    with pytest.raises(RuntimeError, match=message) as error:
        config.resolve_database_url(url)

    rendered = "".join(traceback.format_exception(error.value))
    assert username not in rendered
    assert password not in rendered
    assert "\ufffd" not in rendered


@pytest.mark.parametrize(
    ("userinfo", "username", "password"),
    [
        ("caf%C3%A9:%E5%AF%86%E7%A2%BC", "café", "密碼"),
        ("qa%EF%BF%BD:pw%EF%BF%BD", "qa\ufffd", "pw\ufffd"),
        ("role%40team:pw%3A%2F%3F%40%23", "role@team", "pw:/?@#"),
        ("qa%25FF:pw%25C3", "qa%FF", "pw%C3"),
    ],
)
def test_valid_postgres_credentials_reach_psycopg_unchanged(
    userinfo: str, username: str, password: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from psycopg.conninfo import conninfo_to_dict, make_conninfo

    for variable in ("PGHOSTADDR", "PGSERVICE", "PGOPTIONS"):
        monkeypatch.delenv(variable, raising=False)

    resolved = config.resolve_database_url(
        f"postgresql+psycopg://{userinfo}@db.example:5432/app?sslmode=require"
    )
    assert (resolved.username, resolved.password) == (username, password)
    monkeypatch.setattr(database, "DATABASE_ENGINE_URL", resolved)
    engine = database.create_database_engine()
    args, kwargs = engine.dialect.create_connect_args(engine.url)
    kwargs.pop("context")
    parameters = conninfo_to_dict(make_conninfo(*args, **kwargs))
    assert (parameters["user"], parameters["password"]) == (username, password)
