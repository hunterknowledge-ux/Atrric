"""Router + env loader — provider-neutral contract."""
import os

import pytest

from core import router
from core.env_loader import load_env


def test_task_override(monkeypatch):
    monkeypatch.setenv("ATRRIC_MODEL", "base")
    monkeypatch.setenv("ATRRIC_MODEL_EXTRACT", "cheap")
    assert router.get_model("extract") == "cheap"
    assert router.get_model("report") == "base"
    assert router.get_model() == "base"


def test_no_model_raises(monkeypatch):
    for k in ("ATRRIC_MODEL", "ATRRIC_MODEL_REPORT"):
        monkeypatch.delenv(k, raising=False)
    with pytest.raises(RuntimeError):
        router.get_model("report")


def test_env_loader_parses(tmp_path, monkeypatch):
    monkeypatch.setenv("ATRRIC_TEST_VAR", "old")
    p = tmp_path / ".env"
    p.write_text('# comment\nATRRIC_TEST_VAR="new"\n\nno equals here\n')
    assert load_env(p) is True
    assert os.environ["ATRRIC_TEST_VAR"] == "new"
