#!/usr/bin/env python3
"""Profile speed — measure setiap step dalam ask. Zero ubah, zero dep baru.
Output: breakdown ms per step, tunjuk bottleneck sebenar.
Guna: python scripts/profile_speed.py [--live]  (live = include LLM call)"""
import json, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

def main():
    live = "--live" in sys.argv
    from core import rag
    
    print("=== ATRRIC Speed Profile ===\n")
    
    # 1. Load graph lexical
    t0 = time.perf_counter()
    rag._lex_load()  # lazy load, first call
    t1 = time.perf_counter()
    print(f"1. Load graph lexical: {(t1-t0)*1000:.0f} ms")
    
    # 2. PPR iteration (query representative)
    t0 = time.perf_counter()
    ch = rag._get_rag().retrieve("PTPTN", limit=10)
    ex = rag._lex_expand("PTPTN", {c.text for c in ch}, cap=3)
    t1 = time.perf_counter()
    print(f"2. PPR expansion (PTPTN): {(t1-t0)*1000:.0f} ms — {len(ex)} doc")
    
    # 3. BM25 retrieve alone
    t0 = time.perf_counter()
    ch2 = rag._get_rag().retrieve("PTPTN", limit=10)
    t1 = time.perf_counter()
    print(f"3. BM25 retrieve alone: {(t1-t0)*1000:.0f} ms — {len(ch2)} chunk")
    
    # 4. Total ask (without LLM)
    t0 = time.perf_counter()
    # Simulate context building (no LLM)
    ch3 = rag._get_rag().retrieve("PTPTN", limit=10)
    ex3 = rag._lex_expand("PTPTN", {c.text for c in ch3}, cap=3)
    context = "\n".join(c.text for c in ch3)
    if ex3:
        context += "\n" + "\n".join(d["text"] for d in ex3)
    t1 = time.perf_counter()
    print(f"4. Total retrieval+expansion: {(t1-t0)*1000:.0f} ms")
    
    # 5. Live ask (with LLM, opt-in)
    if live:
        import subprocess
        t0 = time.perf_counter()
        p = subprocess.run([sys.executable, "-m", "atrric", "ask", "PTPTN"],
                          cwd=ROOT, capture_output=True, text=True)
        t1 = time.perf_counter()
        print(f"5. Full ask (with LLM): {(t1-t0)*1000:.0f} ms")
        print(f"   Output length: {len(p.stdout)} chars")
    
    print("\n=== Summary ===")
    print("Bottleneck = step dengan ms tertinggi (excluding LLM)")
    print("Optimize target = step tu, bukan yang lain")

if __name__ == "__main__":
    main()
