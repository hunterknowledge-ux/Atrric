#!/usr/bin/env python3
"""rebuild.py — satu butang, idempotent, zero-LLM, stop-on-fail.
Gegen 1d: _load_records=silver-first; ingest=APPEND (wajib wipe INDEX_DIR);
graph=True=LLM extraction (kita panggil graph=False -> zero kos).
TIDAK wipe graph.json (entity 100 node dah dibayar) — hanya index+silver+lexical dibina semula.
Harness di hujung = tripwire: mana-mana langkah separuh siap -> T2/T3/T7/T10 jerit."""
import shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

def run_py(args):
    p = subprocess.run([sys.executable] + args, cwd=ROOT, capture_output=True, text=True)
    sys.stdout.write(p.stdout)
    if p.returncode != 0:
        sys.stderr.write(p.stderr)
        raise SystemExit(f"GAGAL: {' '.join(args)} (rc={p.returncode})")

def main():
    from core import rag  # import dalam main, mirror pattern harness (proved safe 10/10)

    # 1. wipe index — ingest=APPEND, tanpa wipe = duplikat senyap (7804)
    if rag.INDEX_DIR.exists():
        shutil.rmtree(rag.INDEX_DIR); print(f"[wipe] {rag.INDEX_DIR}")
    else:
        print("[wipe] tiada index untuk dibuang")

    # 2. curate --write — silver fresh dari raw (silver-first confirm)
    print("\n=== 2 curate -> silver ==="); run_py(["scripts/curate.py", "--write"])

    # 3. ingest(graph=False) — index dari silver, NO LLM
    print("\n=== 3 ingest -> index (graph=False) ===")
    n = rag.ingest(limit=0, graph=False)
    print(f"[ingest] {n} dokumen masuk index (zero-LLM)")

    # 4. thicken_graph --write — lexical graph fresh (baca silver, zero-LLM)
    print("\n=== 4 thicken_graph -> lexical ==="); run_py(["scripts/thicken_graph.py", "--write"])

    # 5. harness 10/10 stop-on-fail
    print("\n=== 5 harness ==="); run_py(["scripts/test_atrric.py"])

    print("\n=== REBUILD SIHAT ===")

if __name__ == "__main__":
    main()
