#!/usr/bin/env python3
"""Lapisan lexical ATRRIC — vector-free, LLM-free.
Prior art: TextGCN (Yao+2019, arXiv:1809.05679) bipartite doc-word;
Newman'01 projection via networkx collaboration_weighted_projected_graph;
KET-RAG (SIGKDD'25) text-keyword layer zero-LLM; HippoRAG (NeurIPS'24) PPR query-time.
Dry-run default. --write emit graph_lexical.json. --ppr Q demo retrieval expansion.
TAK sentuh graph.json / core/rag.py."""
import json, re, sys
from collections import Counter
from pathlib import Path
import networkx as nx
from networkx.algorithms import bipartite

ROOT = Path(__file__).resolve().parent.parent
SILVER = ROOT / "silver_data/comments.jsonl"
OUT = ROOT / "graph_lexical.json"
STOP = set("""yang di ke dari pada untuk dengan adalah ini itu dan atau tapi serta dalam
kepada sebagai oleh kerana maka jika tidak bukan tiada ada saya kamu kita mereka dia
aku kau anda kami akan telah sudah boleh perlu harus sangat lebih paling lagi pun
the a an of to in for on with is are was were be been it its this that these those
and or but as at by from not no yes have has had do does did will would can could
i you he she we they me my your our their them his her""".split())
MIN_DF, MAX_DF_RATIO, PAIR_DF, MIN_SHARED, TOP_M = 2, 0.05, 30, 2, 10

def tokens(t):
    return [w for w in re.findall(r"[a-z0-9]{3,}", t.lower()) if w not in STOP]

def build():
    rows = [json.loads(l) for l in SILVER.read_text(encoding="utf-8").splitlines() if l.strip()]
    N = len(rows)
    tsets = [set(tokens(r["text"])) for r in rows]
    df = Counter(w for ts in tsets for w in ts)
    maxdf = max(MIN_DF, int(MAX_DF_RATIO * N))
    keep = {w for w, c in df.items() if MIN_DF <= c <= maxdf}
    pair = {w for w in keep if df[w] <= PAIR_DF}
    B = nx.Graph()
    for i, r in enumerate(rows):
        B.add_node(f"d{i}", bipartite=0, kind="doc", file=r["file"], source=r["source"], idx=i)
    for w in keep:
        B.add_node(w, bipartite=1, kind="term", df=df[w])
    for i, ts in enumerate(tsets):
        for w in ts & keep:
            B.add_edge(f"d{i}", w)
    Bp = nx.Graph()
    Bp.add_nodes_from((n, B.nodes[n]) for n in B if B.nodes[n]["kind"] == "doc")
    for w in pair:
        for d in B[w]:
            Bp.add_edge(d, w)
    docs = [n for n, d in Bp.nodes(data=True) if d.get("kind") == "doc"]
    P = bipartite.collaboration_weighted_projected_graph(Bp, docs)
    for n in P.nodes:  # projection TAK copy attr node -> reattach dari Bp
        P.nodes[n].update(Bp.nodes[n])
    raw = P.number_of_edges()
    for u, v in list(P.edges):
        sh = len(tsets[P.nodes[u]["idx"]] & tsets[P.nodes[v]["idx"]] & pair)
        if sh < MIN_SHARED:
            P.remove_edge(u, v)
        else:
            P.edges[u, v]["shared"] = sh
            P.edges[u, v]["relation"] = "lexical_newman"
    buckets = {}
    for u, v, d in P.edges(data=True):
        buckets.setdefault(u, []).append((d["weight"], v))
        buckets.setdefault(v, []).append((d["weight"], u))
    keepE = set()
    for n, lst in buckets.items():
        for w, m in sorted(lst, reverse=True)[:TOP_M]:
            keepE.add(tuple(sorted((n, m))))
    F = nx.Graph()
    F.add_nodes_from(P.nodes(data=True))
    for u, v in keepE:
        F.add_edge(u, v, **P.edges[u, v])
    return rows, tsets, df, keep, pair, B, F, raw

def stats(rows, df, keep, pair, B, F, raw):
    comp = sorted((len(c) for c in nx.connected_components(F)), reverse=True)
    deg = sorted((d for _, d in F.degree()), reverse=True)
    print(f"docs={len(rows)}  terms_window={len(keep)}  pairing_terms={len(pair)}")
    print(f"bipartite: {B.number_of_nodes()} node, {B.number_of_edges()} edge")
    print(f"projection: raw={raw} -> final={F.number_of_edges()} edge, {F.number_of_nodes()} node")
    print(f"components={len(comp)}  largest={comp[0] if comp else 0}  max_degree={deg[0] if deg else 0}")
    top = sorted(F.edges(data=True), key=lambda e: -e[2]["weight"])[:5]
    for u, v, d in top:
        print(f"  w={d['weight']:.3f} shared={d['shared']}  {F.nodes[u]['file']} <-> {F.nodes[v]['file']}")

def ppr(F, tsets, q, alpha=0.85, tol=1e-6, max_iter=200):
    """Personalized PageRank — power iteration PURE PYTHON (tiada numpy/scipy).
    HippoRAG-style single-step expansion. Dangling mass -> personalization."""
    qt = set(tokens(q))
    nodes = list(F.nodes)
    idx = {n: i for i, n in enumerate(nodes)}
    seeds = [n for n in nodes if tsets[F.nodes[n]["idx"]] & qt]
    if not seeds:
        print("tiada seed lexical untuk query ni"); return
    N = len(nodes)
    p = [0.0] * N
    for s in seeds:
        p[idx[s]] = 1.0 / len(seeds)
    out = [[] for _ in range(N)]
    for u, v, d in F.edges(data=True):
        w = d["weight"]
        out[idx[u]].append((idx[v], w))
        out[idx[v]].append((idx[u], w))
    for i in range(N):
        tot = sum(w for _, w in out[i])
        if tot > 0:
            out[i] = [(j, w / tot) for j, w in out[i]]
    x = p[:]
    diff = 1.0
    for it in range(max_iter):
        nxt = [(1 - alpha) * pv for pv in p]
        dangling = 0.0
        for i in range(N):
            xi = x[i]
            if xi == 0.0:
                continue
            if not out[i]:
                dangling += xi
                continue
            for j, w in out[i]:
                nxt[j] += alpha * xi * w
        if dangling:
            dm = alpha * dangling
            for j in range(N):
                nxt[j] += dm * p[j]
        diff = sum(abs(a - b) for a, b in zip(nxt, x))
        x = nxt
        if diff < tol:
            break
    print(f"  seeds={len(seeds)}  iter={it+1}  L1={diff:.2e}")
    for i in sorted(range(N), key=lambda i: -x[i])[:10]:
        n = nodes[i]
        print(f"  {x[i]:.4f}  {F.nodes[n]['file']}  (doc {F.nodes[n]['idx']})")


if __name__ == "__main__":
    rows, tsets, df, keep, pair, B, F, raw = build()
    assert F.number_of_nodes() == len(rows), "doc node hilang"
    assert not nx.number_of_selfloops(F), "self-loop"
    assert all(d["weight"] > 0 for _, _, d in F.edges(data=True)), "weight <= 0"
    stats(rows, df, keep, pair, B, F, raw)
    if "--ppr" in sys.argv:
        ppr(F, tsets, sys.argv[sys.argv.index("--ppr") + 1])
    if "--write" in sys.argv:
        OUT.write_text(json.dumps(nx.node_link_data(F, edges="edges"), ensure_ascii=False), encoding="utf-8")
        print(f"[write] {OUT}")
    else:
        print("(dry-run — tambah --write untuk emit graph_lexical.json)")
