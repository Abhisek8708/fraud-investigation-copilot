import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from copilot.config import get_settings
from copilot.data.build import build


@pytest.fixture(scope="session")
def built_db(tmp_path_factory) -> Path:
    tmp = tmp_path_factory.mktemp("db")
    s = replace(get_settings(), db_path=tmp / "copilot.db", artifacts_dir=tmp / "artifacts", llm_provider="offline")
    build(s, write_golden=False)
    return s.db_path


@pytest.fixture
def settings(built_db, tmp_path):
    """Fresh copy of the database per test so writes never leak between tests."""
    db = tmp_path / "copilot.db"
    shutil.copy(built_db, db)
    return replace(
        get_settings(),
        db_path=db,
        checkpoint_path=tmp_path / "ckpt.db",
        llm_provider="offline",
        tool_transport="direct",
        artifacts_dir=tmp_path / "artifacts",
    )
