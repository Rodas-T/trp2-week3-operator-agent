"""Shared test fixtures."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from sales_operator.config import Settings  # noqa: E402
from sales_operator.database import init_database  # noqa: E402
from sales_operator.agents.persist import seed_owners  # noqa: E402
from sales_operator.products.catalog import seed_products  # noqa: E402


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        workspace=tmp_path,
        database_path=tmp_path / "test.db",
        memory_dir=tmp_path / "memory",
        traces_dir=tmp_path / "traces",
        eval_dir=tmp_path / "evals",
        kill_switch_file=tmp_path / "KILL_SWITCH",
    )


@pytest.fixture
def db(settings: Settings):
    database = init_database(settings)
    seed_owners(database)
    seed_owners(database)
    seed_products(database)
    yield database
    database.close()


@pytest.fixture
def operator(settings: Settings, db):
    from sales_operator.operator import Operator

    return Operator(settings, db=db)


@pytest.fixture
def prospects(db) -> list[str]:
    ids = []
    for i in range(3):
        pid = f"P-{i}"
        db.execute_write(
            "INSERT INTO prospects (prospect_id, full_name, status, organization_id) "
            "VALUES (?, ?, 'new', NULL)",
            (pid, f"Test {i}"),
        )
        ids.append(pid)
    return ids