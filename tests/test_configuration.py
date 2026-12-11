import os
import runpy
import subprocess
import sys
from pathlib import Path

import pytest

from app import config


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
    assert config.validate_database_url(value) == value


@pytest.mark.parametrize("variable", ["PGHOSTADDR", "PGSERVICE"])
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
        timeout=10,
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
