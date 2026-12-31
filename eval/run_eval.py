#!/usr/bin/env python3
"""Fasa A: doc-level retrieval eval (BM25). Zero LLM, zero kos.
Entry point = rag.retrieve() DIRECT (answer_question collapse ke label, tak cukup).
Metric = Precision@k / Recall@k atas ranked FILE list (dedup first-occurrence,
order = ranking retrieve, kita tak rely pada .score yang belum proven diisi)."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core import rag

K = 5
FETCH = 50  # retrieve tak hormat limit (anomaly 20/10) -> tarik lebih, slice sendiri

def load_map():
    m = {}
    for l in open("silver_data/comments.jsonl", encoding="utf-8"):
        l = l.strip()
        if l:
            r = json.loads(l)
            m[r["text"]] = r["file"]
    return m

def ranked_files(q, smap):
    seen = []
    for c in rag._get_rag().retrieve(q, limit=FETCH):
        f = smap.get(c.text, "??MISMATCH")
        if f not in seen:
            seen.append(f)
    return seen

def main():
    gt = json.load(open("eval/ground_truth.json", encoding="utf-8"))
    smap = load_map()
    present = set(smap.values())
    # guard proven: expected file typo -> auto-fail; warn dulu
    for q, exp in gt.items():
        for f in exp:
            if f not in present:
                print(f"WARN: expected tak wujud dalam silver -> '{f}' (soalan: {q[:30]})")
    ps, rs = [], []
    for q, exp in gt.items():
        exp_set = set(exp)
        rf = ranked_files(q, smap)
        topk = rf[:K]
        hits = [f for f in topk if f in exp_set]
        p = len(hits) / K
        r = len(hits) / len(exp_set) if exp_set else 0.0
        ps.append(p); rs.append(r)
        print(f"\nQ: {q}")
        print(f"  expected : {sorted(exp_set)}")
        print(f"  top{K}     : {topk}")
        print(f"  P@{K}={p:.2f}  R@{K}={r:.2f}")
    print(f"\n=== MACRO  P@{K}={sum(ps)/len(ps):.3f}   R@{K}={sum(rs)/len(rs):.3f} ===")

if __name__ == "__main__":
    main()
