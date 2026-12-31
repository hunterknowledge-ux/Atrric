from pathlib import Path
p = Path("scripts/curate.py"); s = p.read_text(encoding="utf-8")

# (1) sisip parse_youtube sebelum parse_news
anchor_new = "def parse_news(text, fname):"
assert anchor_new in s, "anchor parse_news tak jumpa — paste curate.py kat aku"
py_fn = '''def parse_youtube(text, fname):
    """YouTube raw = satu baris non-blank = satu komen (1:1, bukti screenshot).
    Skip header '#' dan marker '[Post N]'. Lossless: semua text kekal."""
    out = []
    for ln in text.splitlines():
        t = ln.strip()
        if not t or t.startswith("#") or t.startswith("[Post"):
            continue
        out.append({"text": t, "source": "youtube", "file": fname})
    return out


'''
s = s.replace(anchor_new, py_fn + anchor_new, 1)

# (2) routing tiga cabang dalam load_all
old_route = '        recs += parse_news(text, str(p)) if "news" in p.parts else parse_chat(text, p.parts[1], str(p))'
assert old_route in s, "anchor load_all tak jumpa — paste curate.py kat aku"
new_route = '''        if "news" in p.parts:
            recs += parse_news(text, str(p))
        elif "youtube" in p.parts:
            recs += parse_youtube(text, str(p))
        else:
            recs += parse_chat(text, p.parts[1], str(p))'''
s = s.replace(old_route, new_route, 1)

p.write_text(s, encoding="utf-8")
assert "def parse_youtube" in p.read_text(encoding="utf-8"), "write gagal"
print("OK: parse_youtube ditambah + load_all routing 3 cabang, self-check lulus")
