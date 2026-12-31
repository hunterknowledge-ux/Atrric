#!/usr/bin/env python3
"""Event Radar v0 — trace event berita (bertarikh) ke wacana Gen Z (tak bertarikh)
melalui lexical graph. Zero LLM, zero vektor, zero dep baru.
Bridge = Newman weight + shared rare terms (knobs sama thicken_graph, import je).
TIADA jarak masa — discourse sengaja tak bertarikh (falsafah founder)."""
import json, sys
from collections import Counter
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import thicken_graph as tg  # single source of truth utk tokens + knobs

ROOT = Path(__file__).resolve().parent.parent
GF, SF = ROOT / "graph_lexical.json", ROOT / "silver_data/comments.jsonl"
OUT = ROOT / "reports/event_radar.md"
TOP_JIRAN, TOP_TERMS, CAP_NOTE = 8, 6, 10

def main():
    rows = [json.loads(l) for l in SF.read_text(encoding="utf-8").splitlines() if l.strip()]
    g = json.loads(GF.read_text(encoding="utf-8"))
    nodes = {n["id"]: n for n in g["nodes"]}
    adj = {}
    for e in g["edges"]:
        w, sh = e.get("weight", 0.0), e.get("shared", 0)
        adj.setdefault(e["source"], []).append((e["target"], w, sh))
        adj.setdefault(e["target"], []).append((e["source"], w, sh))
    # df window sama thicken_graph -> pair terms utk bridge
    tsets = [set(tg.tokens(r["text"])) for r in rows]
    df = Counter(w for ts in tsets for w in ts)
    N = len(rows)
    pair = {w for w, c in df.items() if tg.MIN_DF <= c <= tg.PAIR_DF}
    news = [n for n in g["nodes"] if n.get("file", "").startswith("raw_data/news")]
    assert len(news) == 2, f"jangka 2 node berita, dapat {len(news)}"
    L = [f"# Event Radar v0 — berita ↔ wacana Gen Z\n",
         f"corpus: {N} docs | graph: {len(nodes)} node, {len(g['edges'])} edge | pair terms: {len(pair)}",
         "\n> Wacana TIADA timestamp (falsafah founder) — radar ukur **jambatan topik**, bukan jarak masa.",
         "> Nipis = berita pendek; senyap = event tak gerak wacana (dua-dua finding, bukan bug).\n"]
    for n in sorted(news, key=lambda x: x.get("idx", 0)):
        r = rows[n["idx"]]
        date = r.get("date") or r.get("published") or "?"
        title = r["text"].split("\n")[0][:70]
        es = sorted(adj.get(n["id"], []), key=lambda x: -x[1])
        L.append(f"\n## [{date}] `{n['file'].split('/')[-1]}`")
        L.append(f"- berita: \"{title}…\"")
        L.append(f"- jiran wacana: **{len(es)}**" + (" — cap TOP_M=10 dicapai, mungkin lebih" if len(es) >= CAP_NOTE else ""))
        if not es:
            L.append("- **TIADA jambatan lexical** — event senyap dalam wacana.")
            continue
        for j, w, sh in es[:TOP_JIRAN]:
            jn = nodes[j]
            bridge = sorted(tsets[n["idx"]] & tsets[jn["idx"]] & pair, key=lambda x: df[x])[:TOP_TERMS]
            snip = rows[jn["idx"]]["text"][:80].replace("\n", " ")
            L.append(f"  - w={w:.3f} | {jn['source']} doc{jn['idx']} | bridge: {', '.join(bridge) or '—'} | \"{snip}…\"")
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    print(f"\n[write] {OUT}")

if __name__ == "__main__":
    main()
