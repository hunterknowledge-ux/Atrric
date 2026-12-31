from pathlib import Path

p = Path("core/rag.py")
lines = p.read_text(encoding="utf-8").splitlines(keepends=True)

start = next((i for i, l in enumerate(lines) if l.strip() == "def _load_records():"), None)
if start is None:
    print("FAIL: anchor 'def _load_records():' tak jumpa"); raise SystemExit(1)
end = next((j for j in range(start + 1, len(lines)) if lines[j].strip() == "return docs"), None)
if end is None:
    print("FAIL: anchor 'return docs' tak jumpa selepas def"); raise SystemExit(1)

new = '''def _load_records():
    """Silver-first: baca silver_data/comments.jsonl (deduped+provenanced).
    Fallback raw .json hanya jika silver kosong (backward compat)."""
    docs = []
    silver = ROOT / "silver_data" / "comments.jsonl"
    if silver.exists():
        print(f"[ingest] silver layer: {silver}")
        for line in silver.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            text = rec.get("text", "")
            if text:
                docs.append(Chunk(
                    text=text,
                    title=rec.get("title", ""),
                    source=rec.get("source", "silver"),
                ))
        print(f"[ingest] {len(docs)} rekod dari silver")
    if not docs:
        print("[ingest] silver kosong -> fallback raw .json")
        for folder in [ROOT / "raw_data", ROOT / "threads", ROOT / "youtube"]:
            if not folder.exists():
                continue
            for path in sorted(folder.rglob("*")):
                if path.suffix.lower() != ".json":
                    continue
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                except Exception:
                    continue
                if isinstance(data, dict):
                    for key in ("comments", "posts", "items", "data"):
                        if isinstance(data.get(key), list):
                            data = data[key]
                            break
                else:
                    data = [data]
                if not isinstance(data, list):
                    continue
                for rec in data:
                    if not isinstance(rec, dict):
                        continue
                    text = rec.get("text") or rec.get("content") or ""
                    if text:
                        docs.append(Chunk(
                            text=text,
                            title=rec.get("title", ""),
                            source=rec.get("source", path.name),
                        ))
    return docs
'''

lines[start:end + 1] = [new]
p.write_text("".join(lines), encoding="utf-8")

# self-check: confirm string baru ada dalam fail
chk = p.read_text(encoding="utf-8")
assert "[ingest] silver layer:" in chk, "write gagal — silver string tak ada"
print(f"OK: _load_records diganti (baris {start+1}-{end+1}), self-check lulus")
