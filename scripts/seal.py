#!/usr/bin/env python3
"""Provenance layer: SHA-256 manifest over silver_data (json + jsonl)."""
import json
import hashlib
from pathlib import Path
from datetime import datetime


def seal_file(fp: Path) -> dict:
    b = fp.read_bytes()
    return {"path": str(fp), "size": len(b),
            "sha256": hashlib.sha256(b).hexdigest(),
            "sealed_at": datetime.now().isoformat()}


def main():
    silver = Path("silver_data")
    man = Path("manifest")
    man.mkdir(exist_ok=True)
    files = sorted([f for pat in ("*.json", "*.jsonl") for f in silver.glob(pat)])
    if not files:
        print("silver_data kosong — run curate.py --write dulu")
        return
    sealed = [seal_file(f) for f in files]
    out = man / f"manifest_{datetime.now():%Y%m%d_%H%M%S}.json"
    out.write_text(json.dumps(sealed, indent=2))
    print(f"✓ Sealed {len(sealed)} files -> {out}")
    for r in sealed:
        print(f"   {r['path']}  sha256={r['sha256'][:16]}…  {r['size']}B")


if __name__ == "__main__":
    main()
