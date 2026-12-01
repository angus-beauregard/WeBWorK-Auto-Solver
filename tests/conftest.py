import pytest
from webwork_bot.config import load_config


@pytest.fixture
def cfg(tmp_path):
    return load_config(data_dir=tmp_path / "data", logs_dir=tmp_path / "logs")
