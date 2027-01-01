#!/usr/bin/env python3
"""Eval v2 — ablation BM25 vs PPR(graph lexical). Zero LLM, zero vector, zero numpy.
Arms: (a) BM25 Tantivy -> ranked file; (b) PPR pure-python atas graph_lexical.json -> ranked file.
Extra: nonseed@10 = doc top-10 PPR yang TAK sebut token query (graph-only discovery),
speed per arm. Soalan dengan expected-file tak wujud dalam silver = auto-excluded (dilaporkan).
Macro atas soalan layak. Graph load SEKALI (di luar timing arm)."""
import json, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import networkx as nx
import thicken_graph as tg
from core import rag

K, FETCH = 5, 50

def load():
    rows = [json.loads(l) for l in (ROOT/"silver_data/comments.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    gf = ROOT/"graph_lexical.json"
    if not gf.exists():
        sys.exit("graph_lexical.json tiada — run dulu: python scripts/thicken_graph.py --write")
    F = nx.node_link_graph(json.loads(gf.read_text(encoding="utf-8")),
                           directed=False, multigraph=False, edges="edges")
    assert F.number_of_nodes() == len(rows), "graph/silver desync — re-write graph"
    assert all("idx" in F.nodes[n] and "file" in F.nodes[n] for n in F), "node attr hilang"
    tsets = [set(tg.tokens(r["text"])) for r in rows]
    smap = {r["text"]: r["file"] for r in rows}
    return rows, F, tsets, smap

def ppr_scores(F, tsets, q, alpha=0.85, tol=1e-6, max_iter=200):
    """Power iteration pure-python (algorithm proven converged iter=45 sesi lepas)."""
    qt = set(tg.tokens(q))
    nodes = list(F.nodes); idx = {n: i for i, n in enumerate(nodes)}
    seeds = [n for n in nodes if tsets[F.nodes[n]["idx"]] & qt]
    if not seeds:
        return [], set(), 0
    N = len(nodes); p = [0.0]*N
    for s in seeds: p[idx[s]] = 1.0/len(seeds)
    out = [[] for _ in range(N)]
    for u, v, d in F.edges(data=True):
        w = d["weight"]; out[idx[u]].append((idx[v], w)); out[idx[v]].append((idx[u], w))
    for i in range(N):
        t = sum(w for _, w in out[i])
        if t > 0: out[i] = [(j, w/t) for j, w in out[i]]
    x = p[:]; it = 0
    for it in range(max_iter):
        nxt = [(1-alpha)*pv for pv in p]; dang = 0.0
        for i in range(N):
            xi = x[i]
            if xi == 0.0: continue
            if not out[i]: dang += xi; continue
            for j, w in out[i]: nxt[j] += alpha*xi*w
        if dang:
            dm = alpha*dang
            for j in range(N): nxt[j] += dm*p[j]
        diff = sum(abs(a-b) for a, b in zip(nxt, x)); x = nxt
        if diff < tol: break
    order = sorted(range(N), key=lambda i: -x[i])
    return [nodes[i] for i in order], set(seeds), it+1

def ranked_files_from_nodes(F, nodes):
    seen = []
    for n in nodes:
        f = F.nodes[n]["file"]
        if f not in seen: seen.append(f)
    return seen

def bm25_files(q, smap):
    seen = []
    for c in rag._get_rag().retrieve(q, limit=FETCH):
        f = smap.get(c.text, "??MISMATCH")
        if f not in seen: seen.append(f)
    return seen

def prf(top, exp):
    es = set(exp); hits = [f for f in top if f in es]
    return len(hits)/K, (len(hits)/len(es) if es else 0.0)

def bm25_docs(q, smap, limit):
    out = []
    for c in rag._get_rag().retrieve(q, limit=limit):
        out.append(smap.get(c.text, "??MISMATCH"))
    return out

def ppr_docs(pn, F, limit):
    return [F.nodes[n]["file"] for n in pn[:limit]]

def doc_metrics(top_docs, exp, K=10):
    es = set(exp); top = top_docs[:K]
    rel = [1 if f in es else 0 for f in top]
    prec = sum(rel)/K
    dom = (sum(rel)/len(top)) if top else 0.0
    hits = 0; ap = 0.0
    for j, r in enumerate(rel, 1):
        if r:
            hits += 1; ap += hits/j
    ap = ap/sum(rel) if sum(rel) else 0.0
    return prec, dom, ap

def main():
    rows, F, tsets, smap = load()
    gt = json.loads((ROOT/"eval/ground_truth.json").read_text(encoding="utf-8"))
    present = set(smap.values())
    acc = {"bm25": [], "ppr": [], "bdoc": [], "pdoc": []}; tb = tp = 0.0
    for q, exp in gt.items():
        missing = [f for f in exp if f not in present]
        if missing:
            print(f"\nQ: {q}\n  [EXCLUDED: expected-file tak wujud dalam silver: {missing}]")
            continue
        t0 = time.perf_counter(); bf = bm25_files(q, smap)[:K]; t1 = time.perf_counter()
        pn, seeds, it = ppr_scores(F, tsets, q); t2 = time.perf_counter()
        pf = ranked_files_from_nodes(F, pn)[:K]
        nonseed = sum(1 for n in pn[:10] if n not in seeds)
        pb, rb = prf(bf, exp); pp, rp = prf(pf, exp)
        bd = bm25_docs(q, smap, 10)
        pd = ppr_docs(pn, F, 10)
        bdp, bdd, bda = doc_metrics(bd, exp)
        pdp, pdd, pda = doc_metrics(pd, exp)
        acc["bdoc"].append((bdp, bda)); acc["pdoc"].append((pdp, pda))
        acc["bm25"].append((pb, rb)); acc["ppr"].append((pp, rp))
        tb += t1-t0; tp += t2-t1
        print(f"\nQ: {q}")
        print(f"  BM25  P@{K}={pb:.2f} R@{K}={rb:.2f}  ({(t1-t0)*1000:.0f} ms)")
        print(f"  PPR   P@{K}={pp:.2f} R@{K}={rp:.2f}  ({(t2-t1)*1000:.0f} ms, iter={it}, seeds={len(seeds)}, nonseed@10={nonseed})")
        print(f"  top5 BM25: {bf}")
        print(f"  top5 PPR : {pf}")
        print(f"  doc BM25 P@10={bdp:.2f} dom={bdd:.2f} MAP={bda:.2f}")
        print(f"  doc PPR  P@10={pdp:.2f} dom={pdd:.2f} MAP={pda:.2f}")
    n = len(acc["bm25"])
    if n == 0: sys.exit("tiada soalan layak")
    mb = sum(p for p, _ in acc["bm25"])/n; mr = sum(r for _, r in acc["bm25"])/n
    mp = sum(p for p, _ in acc["ppr"])/n;  mrp = sum(r for _, r in acc["ppr"])/n
    print(f"\n=== MACRO ({n} soalan layak)  BM25 P@{K}={mb:.3f} R@{K}={mr:.3f} | PPR P@{K}={mp:.3f} R@{K}={mrp:.3f} ===")
    mbdp = sum(v[0] for v in acc["bdoc"])/n; mbda = sum(v[1] for v in acc["bdoc"])/n
    mpdp = sum(v[0] for v in acc["pdoc"])/n; mpda = sum(v[1] for v in acc["pdoc"])/n
    print(f"=== DOC-LEVEL ({n}) BM25 P@10={mbdp:.3f} MAP={mbda:.3f} | PPR P@10={mpdp:.3f} MAP={mpda:.3f} ===")
    print(f"=== speed total: BM25 {tb*1000:.0f} ms | PPR {tp*1000:.0f} ms (graph load sekali, tidak dikira) ===")

if __name__ == "__main__":
    main()
