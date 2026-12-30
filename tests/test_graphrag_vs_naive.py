"""Retrieval ablation: BM25-only (naive) vs BM25 + graph expansion.
Offline, zero LLM cost. Seed for the evaluation framework:
the graph layer must recall what lexical search alone misses."""


def test_naive_misses_graph_finds(engine):
    g = engine.nx.MultiDiGraph()
    g.add_edge("PTPTN", "STPM", relation="alternatif")
    engine._save_graph(g)
    r = engine.RAG()

    q = "PTPTN"
    naive = {c.text for c in r._search(q, 3)}
    graph = {c.text for c in r.retrieve(q, limit=3)}

    stpm = "Ramai pilih STPM sebab murah dan diiktiraf."
    assert stpm not in naive   # lexical alone cannot reach it
    assert stpm in graph       # graph expansion recalls it
    assert naive <= graph      # expansion never loses naive hits
