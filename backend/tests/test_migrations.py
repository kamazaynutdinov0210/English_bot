"""Migration-chain regression tests.

A downgrade must remove EVERYTHING it created - including PostgreSQL ENUM
types, which are standalone objects that do NOT disappear with their tables.
A leftover type breaks the next `alembic upgrade head`
(`type "contentstatus" already exists`).

These tests run the real Alembic chain against a temporary SQLite database.
The PostgreSQL-specific behaviour (DROP TYPE) is verified by the CI job,
which runs the same up/down/up cycle against a real PostgreSQL 16.
"""

from __future__ import annotations

import os
import pathlib
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
BACKEND = REPO / "backend"
ALEMBIC = REPO / ".venv" / "Scripts" / "alembic.exe"
if not ALEMBIC.exists():  # POSIX layout
    ALEMBIC = REPO / ".venv" / "bin" / "alembic"


def _alembic_env(db_path: pathlib.Path) -> dict[str, str]:
    env = dict(os.environ)
    env["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_path.as_posix()}"
    env["BOT_TOKEN"] = "123456:TEST"
    env["SECRET_KEY"] = "test-secret-key-test-secret-key-32b"
    env["APP_ENV"] = "test"
    return env


def _run_alembic(db_path: pathlib.Path, *args: str) -> None:
    r = subprocess.run(
        [str(ALEMBIC), *args],
        cwd=BACKEND,
        env=_alembic_env(db_path),
        capture_output=True,
        text=True,
    )
    out = (r.stdout or "") + (r.stderr or "")
    if r.returncode != 0:
        pytest.fail(f"alembic {' '.join(args)} failed:\n{out[-4000:]}")


@pytest.mark.skipif(not ALEMBIC.exists(), reason="alembic console script not available")
def test_migration_chain_round_trips(tmp_path: pathlib.Path) -> None:
    """upgrade head -> downgrade base -> upgrade head must all succeed."""
    import sqlite3

    db_path = tmp_path / "migrations.db"

    _run_alembic(db_path, "upgrade", "head")
    con = sqlite3.connect(db_path)
    assert con.execute("select version_num from alembic_version").fetchone()[0] == "c8d4e1a6b902"
    con.close()

    _run_alembic(db_path, "downgrade", "base")
    con = sqlite3.connect(db_path)
    tables = [r[0] for r in con.execute("select name from sqlite_master where type='table'").fetchall()]
    con.close()
    assert tables == ["alembic_version"], f"tables left after downgrade base: {tables}"

    # The critical part: a second upgrade must not fail on leftover objects.
    _run_alembic(db_path, "upgrade", "head")
    con = sqlite3.connect(db_path)
    assert con.execute("select version_num from alembic_version").fetchone()[0] == "c8d4e1a6b902"
    con.close()


@pytest.mark.skipif(not ALEMBIC.exists(), reason="alembic console script not available")
def test_speaking_idempotency_constraint_is_scoped_per_user(tmp_path: pathlib.Path) -> None:
    """The idempotency key must be unique per (user_id, key), not globally."""
    import sqlite3

    db_path = tmp_path / "constraint.db"
    _run_alembic(db_path, "upgrade", "head")
    con = sqlite3.connect(db_path)
    sql = con.execute("select sql from sqlite_master where name='speaking_attempts'").fetchone()[0]
    con.close()
    assert "uq_speaking_attempt_user_idempotency" in sql, sql
    assert "UNIQUE (user_id, idempotency_key)" in sql, sql

    # The downgrade must restore the original global constraint.
    _run_alembic(db_path, "downgrade", "b3f2a9c1d4e7")
    con = sqlite3.connect(db_path)
    sql = con.execute("select sql from sqlite_master where name='speaking_attempts'").fetchone()[0]
    con.close()
    assert "UNIQUE (idempotency_key)" in sql, sql
    assert "uq_speaking_attempt_user_idempotency" not in sql, sql


def test_postgres_downgrades_drop_enum_types() -> None:
    """Static guard: every PostgreSQL enum type must be dropped on downgrade.

    A missed type breaks `alembic downgrade base` -> `alembic upgrade head`.
    The list mirrors the `sa.Enum(..., name=...)` declarations in the migrations.
    """
    import re

    initial = (BACKEND / "alembic" / "versions" / "81ac853c98c5_initial_schema.py").read_text(encoding="utf-8")
    speaking = (BACKEND / "alembic" / "versions" / "b3f2a9c1d4e7_add_speaking.py").read_text(encoding="utf-8")
    sources = initial + "\n" + speaking

    # every enum created by the migrations
    created = set(re.findall(r"sa\.Enum\([^)]*?name=['\"]([a-z]+)['\"]", sources))
    assert created, "no enum types detected in the migrations"

    # every enum dropped on downgrade - both the inline DROP TYPE form and the
    # list form passed to the _drop_enum_types() helper.
    dropped = set(re.findall(r"DROP TYPE IF EXISTS ['\"]([a-z]+)['\"]", sources))
    for block in re.findall(r"_drop_enum_types\(\s*\[(.*?)\]", sources, re.DOTALL):
        dropped |= set(re.findall(r"['\"]([a-z]+)['\"]", block))

    missing = created - dropped
    assert not missing, f"enum types created but never dropped on downgrade: {sorted(missing)}"


if __name__ == "__main__":  # pragma: no cover
    sys.exit(pytest.main([__file__, "-v"]))
