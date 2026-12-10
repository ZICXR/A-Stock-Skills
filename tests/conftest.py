import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from skills import load_skill


@pytest.fixture
def ds(monkeypatch):
    module = load_skill("01-infra/astock-data-source")
    monkeypatch.setattr(module.time, "sleep", lambda _: None)
    return module


@pytest.fixture
def screener(monkeypatch, tmp_path):
    module = load_skill("05-quant/screener")
    monkeypatch.setattr(module._cache, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(module, "PROGRESS_FILE", tmp_path / "progress.json")
    return module


@pytest.fixture
def technical():
    return load_skill("04-stock-analysis/stock-technical-analysis")
