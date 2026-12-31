#!/usr/bin/env python3
"""Silver layer: parse raw .txt (chat + news frontmatter) -> dedup -> clean -> JSONL.
Built-in only (re/json/hashlib/pathlib). No C-extensions. Phone-safe."""
import re
import json
import hashlib
from pathlib import Path

CHAT_PREFIX = re.compile(r'^(OP|R(?::R)*):\s*(.*)')
FM_KEY = re.compile(r'^(\w+)\s*:\s*(.+)$')
TITLE_LINE = re.compile(r'^\[Title\]\s*(.+)$')


def parse_chat(text, source, fname):
    """Indentation-aware. Prefix line (OP:/R:/R:R:) = komen baru (prefix stripped).
    Indented line = continuation, join ke current. Non-indented non-prefix =
    standalone komen baru (YouTube 1:1). drop_op: youtube OP:=tajuk video (skip);
    threads OP:=original post (keep)."""
    drop_op = (source == "youtube")
    out, post, cur = [], None, None

    def flush():
        nonlocal cur
        if cur:
            body = " ".join(l.strip() for l in cur["lines"] if l.strip())
            if body:
                out.append({"text": body, "level": cur["level"],
                            "post": post, "source": source, "file": fname})
        cur = None

    for raw in text.splitlines():
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        if s == "---":
            flush(); continue
        if s.startswith("[Post"):
            flush(); post = s; continue
        indented = raw[:1] in (" ", "\t")
        m = CHAT_PREFIX.match(s)
        if m:
            lvl = m.group(1)
            if lvl == "OP" and drop_op:
                flush(); continue          # youtube: OP = tajuk, buang
            flush()
            cur = {"level": lvl, "lines": [m.group(2)]}
        elif indented and cur is not None:
            cur["lines"].append(s)         # continuation (threads bullet)
        else:
            flush()
            cur = {"level": "", "lines": [s]}   # standalone (youtube 1:1)
    flush()
    return out


def parse_news(text, fname):
    """One article per file. YAML-ish frontmatter -> provenance fields,
    [Title] -> title field + prepended to text, rest -> body."""
    parts = Path(fname).parts
    date = parts[parts.index("news") + 1] if "news" in parts else None
    meta = {"source": "news", "date": date, "slug": Path(fname).stem, "file": fname}
    lines = text.splitlines()

    i = 0
    while i < len(lines) and not lines[i].strip():
        i += 1
    if i < len(lines) and lines[i].strip() == "---":          # frontmatter block
        i += 1
        while i < len(lines) and lines[i].strip() != "---":
            m = FM_KEY.match(lines[i].strip())
            if m:
                k, v = m.group(1), m.group(2).strip()
                meta["publisher" if k == "source" else k] = v  # source->publisher, rest provenance
            i += 1
        i += 1                                                  # skip closing ---

    body, title = [], ""
    for l in lines[i:]:
        s = l.strip()
        if not s or s.startswith("#"):
            continue
        tm = TITLE_LINE.match(s)
        if tm:
            title = tm.group(1).strip()
            continue
        body.append(s)
    if title:
        meta["title"] = title
    meta["text"] = ((title + " " + " ".join(body)) if title else " ".join(body)).strip()
    return [meta]


def load_all(root="raw_data"):
    recs = []
    for p in sorted(Path(root).rglob("*.txt")):
        text = p.read_text(encoding="utf-8", errors="replace")
        if "news" in p.parts:
            recs += parse_news(text, str(p))
        else:
            recs += parse_chat(text, p.parts[1], str(p))
    return recs


def curate(recs, min_len=10):
    seen, clean = set(), []
    for r in recs:
        t = re.sub(r"\s+", " ", r["text"]).strip()
        if not t:
            continue
        if r["source"] != "news" and len(t) < min_len:          # spam pendek (chat only)
            continue
        h = hashlib.sha256(t.encode()).hexdigest()
        if h in seen:
            continue                                             # exact dedup
        seen.add(h)
        r["text"] = t
        clean.append(r)
    return clean


def main():
    import sys
    recs = load_all()
    clean = curate(recs)
    groups = {}
    for r in clean:
        key = r.get("publisher", r["source"]) if r["source"] == "news" else r["source"]
        groups.setdefault(key, []).append(r)
    print(f"Parsed {len(recs)} raw -> {len(clean)} clean (dedup+filter)")
    for key, rows in groups.items():
        print(f"\n=== {key}: {len(rows)} ===")
        for r in rows[:2]:
            tag = r.get("level", "doc")
            print(f"  [{tag}] {r['text'][:90]}")
    if "--write" in sys.argv:
        Path("silver_data").mkdir(exist_ok=True)
        with open("silver_data/comments.jsonl", "w", encoding="utf-8") as f:
            for r in clean:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"\n✓ Wrote silver_data/comments.jsonl ({len(clean)} records)")
    else:
        print("\n(dry-run — tambah --write untuk emit JSONL)")


if __name__ == "__main__":
    main()
