"""Sandbox: isolated index/graph/corpus + dummy credentials.
Zero network, zero pollution of the real index."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture
def engine(tmp_path, monkeypatch):
    import core.rag as rag

    monkeypatch.setattr(rag, "INDEX_DIR", tmp_path / "idx")
    monkeypatch.setattr(rag, "GRAPH_FILE", tmp_path / "graph.json")
    monkeypatch.setattr(rag, "CORPUS_FILE", tmp_path / "corpus.json")
    monkeypatch.setattr(rag, "MODEL", "test-model")
    monkeypatch.setattr(rag, "API_KEY", "test-key")

    docs = [
        rag.Chunk(text="PTPTN hutang pendidikan membebankan graduan muda.",
                  title="PTPTN beban", source="t1#post1"),
        rag.Chunk(text="Gaji permulaan rendah, kos sara hidup meningkat.",
                  title="Gaji rendah", source="t1#post2"),
        rag.Chunk(text="Ramai pilih STPM sebab murah dan diiktiraf.",
                  title="STPM alternatif", source="t2#post1"),
    ]
    monkeypatch.setattr(rag, "_load_records", lambda: docs)
    rag.ingest(graph=False)
    return rag
