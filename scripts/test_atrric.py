#!/usr/bin/env python3
"""ATRRIC test harness — satu command safety net. Zero dep baru, zero LLM (default).
Setiap test = invariant proven 31 Dis 2026. FAIL = sesuatu berubah:
regression (fix punca) ATAU intended change (update baseline, commit berasingan).
Guna: python scripts/test_atrric.py         (semua guard offline, ~15s)
      python scripts/test_atrric.py --live  (+ satu call LLM end-to-end)"""
import json, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

RESULTS = []

def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))

def run(cmd):
    return subprocess.run([sys.executable] + cmd, cwd=ROOT, capture_output=True, text=True)

def main():
    live = "--live" in sys.argv
    from core import rag
    silver_p = ROOT / "silver_data/comments.jsonl"
    graph_p = ROOT / "graph_lexical.json"
    base_p = ROOT / "eval/baseline_v2.json"

    # T0 aset wujud
    ok = all(p.exists() for p in (silver_p, graph_p, base_p)) and Path(rag.INDEX_DIR).exists()
    check("T0 aset wujud (silver, graph_lexical, baseline, index)", ok)
    if not ok:
        _finish(); return
    rows = [json.loads(l) for l in silver_p.read_text(encoding="utf-8").splitlines() if l.strip()]

    # T1 silver integrity
    bad = [r for r in rows if not r.get("text", "").strip() or not r.get("file")]
    miss = [f for f in sorted({r["file"] for r in rows}) if not (ROOT / f).exists()]
    check("T1 silver integrity (text+file ada, raw wujud)", not bad and not miss,
          f"{len(rows)} rekod, raw missing={miss or 'tiada'}")

    # T2 silver sync dgn curate semasa
    p = run(["scripts/curate.py"])
    m = re.search(r"Parsed (\d+) raw -> (\d+) clean", p.stdout)
    ok = bool(m) and int(m.group(2)) == len(rows)
    check("T2 silver sync dgn curate", ok, f"curate clean={m.group(2) if m else '?'} vs silver={len(rows)}")

    # T3 graph-silver sync + edge valid
    g = json.loads(graph_p.read_text(encoding="utf-8"))
    nodes, edges = g["nodes"], g["edges"]
    ok = len(nodes) == len(rows)
    for n in nodes:
        i = n.get("idx")
        if not (isinstance(i, int) and 0 <= i < len(rows) and n.get("file") == rows[i]["file"]):
            ok = False; break
    eok = all(e.get("weight", 0) > 0 and e.get("shared", 0) >= 2 for e in edges)
    check("T3 graph sync (node==silver, idx->file, edge valid)", ok and eok,
          f"{len(nodes)} node, {len(edges)} edge")

    # T4 tokenizer parity
    import thicken_graph as tg
    badn = sum(1 for r in rows if set(tg.tokens(r["text"])) != rag._lex_tokens(r["text"]))
    check("T4 tokenizer parity thicken_graph==core.rag", badn == 0, f"mismatch={badn}")

    # T5 expansion nonseed + cap
    ex = rag._lex_expand("PTPTN", set(), cap=3)
    qt = rag._lex_tokens("PTPTN")
    ok = 0 < len(ex) <= 3 and all(not (rag._lex_tokens(d["text"]) & qt) for d in ex)
    check("T5 expansion nonseed, cap hormat", ok, f"{len(ex)} doc")

    # T6 retrieve chunks mappable ke silver
    ch = rag._get_rag().retrieve("PTPTN", limit=10)
    smap = {r["text"] for r in rows}
    ok = len(ch) > 0 and all(c.text in smap for c in ch)
    check("T6 retrieve chunks semua mappable ke silver", ok, f"{len(ch)} chunk")

    # T7 eval v2 == baseline committed
    p = run(["eval/run_eval_v2.py"])
    m = re.search(r"MACRO \((\d+) soalan layak\)\s+BM25 P@5=([\d.]+) R@5=([\d.]+) \| PPR P@5=([\d.]+) R@5=([\d.]+)", p.stdout)
    if not m:
        check("T7 eval v2 parse", False, "MACRO line tak jumpa dalam output")
    else:
        b = json.loads(base_p.read_text(encoding="utf-8"))
        got = {"n": int(m.group(1)), "bm25_p": round(float(m.group(2)), 3), "bm25_r": round(float(m.group(3)), 3),
               "ppr_p": round(float(m.group(4)), 3), "ppr_r": round(float(m.group(5)), 3)}
        check("T7 eval v2 == baseline", got == b, f"got={got} baseline={b}")

    # T9 abstention: negatives mesti 0 chunks (phrase mode tutup semua pintu sisi)
    negs = ["piala dunia", "quantum computing", "taylor swift", "banjir"]
    o9 = rag._get_rag()
    leak = [q for q in negs if len(o9.retrieve(q, limit=5)) != 0]
    check("T9 abstention negatives 0 chunks", not leak, f"leak={leak or 'tiada'}")

    # T10 index-silver sync: num_docs == silver rows (tutup lubang append/stale)
    ix10 = rag._open_index(); s10 = ix10.searcher()
    nd = getattr(s10, "num_docs", None)
    check("T10 index doc count == silver rows", nd == len(rows), f"index={nd} silver={len(rows)}")

    # T8 live (opt-in, kos LLM)
    if live:
        p = run(["-m", "atrric", "ask", "PTPTN"])
        check("T8 ask end-to-end (LLM)", "SUMBER:" in p.stdout, p.stdout[-60:].replace("\n", " "))

    _finish()

def _finish():
    fails = [n for n, ok in RESULTS if not ok]
    print(f"\n=== {len(RESULTS) - len(fails)}/{len(RESULTS)} PASS ===" + (f" FAIL: {fails}" if fails else " semua hijau"))
    sys.exit(1 if fails else 0)

if __name__ == "__main__":
    main()
