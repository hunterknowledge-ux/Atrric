"""Offline engine tests — current API, zero LLM calls."""
import json

import pytest


def test_ingest_counts(engine):
    assert engine.CORPUS_FILE.exists()
    assert len(json.loads(engine.CORPUS_FILE.read_text())) == 3


def test_bm25_retrieval(engine):
    r = engine.RAG()
    hits = r.retrieve("gaji kos sara", limit=2)
    assert hits
    assert "gaji" in hits[0].text.lower()
    assert isinstance(hits[0].score, float)


def test_graph_expansion_adds_recall(engine):
    g = engine.nx.MultiDiGraph()
    g.add_edge("PTPTN", "STPM", relation="alternatif")
    engine._save_graph(g)
    r = engine.RAG()
    hits = r.retrieve("PTPTN", limit=3)
    assert any("STPM" in c.text for c in hits)


def test_graph_context(engine):
    g = engine.nx.MultiDiGraph()
    g.add_edge("PTPTN", "STPM", relation="alternatif")
    engine._save_graph(g)
    r = engine.RAG()
    ctx = r.graph_context("PTPTN")
    assert "STPM" in ctx and "alternatif" in ctx


def test_empty_query_raises(engine):
    with pytest.raises(ValueError):
        engine.answer_question("")
