import pytest
from webwork_bot import auto_solve
from webwork_bot.config import load_config

REAL_PACE = auto_solve.pace


@pytest.fixture
def cfg(tmp_path):
    return load_config(data_dir=tmp_path / "data", logs_dir=tmp_path / "logs")


@pytest.fixture(autouse=True)
def no_pacing(monkeypatch):
    monkeypatch.setattr(auto_solve, "pace", lambda *a, **k: None)
