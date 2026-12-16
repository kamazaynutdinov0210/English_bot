"""DATABASE_URL normalization: provider URLs must get the async driver."""

import pytest

from app.config import Settings, normalize_database_url


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("postgres://u:p@h:5432/db", "postgresql+asyncpg://u:p@h:5432/db"),
        ("postgresql://u:p@h/db", "postgresql+asyncpg://u:p@h/db"),
        ("postgresql+asyncpg://u:p@h/db", "postgresql+asyncpg://u:p@h/db"),
        ("sqlite+aiosqlite:///./english_bot.db", "sqlite+aiosqlite:///./english_bot.db"),
        ("sqlite+aiosqlite:///:memory:", "sqlite+aiosqlite:///:memory:"),
    ],
)
def test_normalize_database_url(raw: str, expected: str) -> None:
    assert normalize_database_url(raw) == expected


def test_settings_normalizes_env_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgres://u:p@dpg-example/english")
    assert Settings().database_url == "postgresql+asyncpg://u:p@dpg-example/english"


def test_production_check_runs_in_bot_and_worker_entry_points() -> None:
    import inspect

    from app.bot import runner
    from app.worker import main as worker

    assert "validate_production()" in inspect.getsource(runner.amain)
    assert "validate_production()" in inspect.getsource(worker.amain)
