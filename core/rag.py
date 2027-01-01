"""
core/rag.py — ATRRIC vectorless intelligence engine.
Tantivy (BM25 lexical) + NetworkX (graph) + OpenAI SDK (multi-provider).
Contract: answer_question(q, top_k) -> {"answer", "sources"}
"""

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

from openai import OpenAI
import networkx as nx
import tantivy

# ─────────────────────────────────────────────────────────
# CONFIGURATION
# ─────────────────────────────────────────────────────────
BATCH_SIZE         = int(os.getenv("ATRRIC_BATCH_SIZE", "10"))
INGEST_CAP         = int(os.getenv("ATRRIC_INGEST_CAP", "100"))
MAX_TOKENS_INGEST  = int(os.getenv("ATRRIC_MAX_TOKENS_INGEST", "1200"))
MAX_TOKENS_ANSWER  = int(os.getenv("ATRRIC_MAX_TOKENS_ANSWER", "2048"))
TEMPERATURE        = float(os.getenv("ATRRIC_TEMPERATURE", "0.0"))
RETRIEVAL_TOP_K    = int(os.getenv("ATRRIC_TOP_K", "4"))
GRAPH_SEEDS        = int(os.getenv("ATRRIC_GRAPH_SEEDS", "5"))
GRAPH_NEIGHBORS    = int(os.getenv("ATRRIC_GRAPH_NEIGHBORS", "8"))
GRAPH_SUCC_LIMIT   = int(os.getenv("ATRRIC_GRAPH_SUCC", "6"))
GRAPH_LINES        = int(os.getenv("ATRRIC_GRAPH_LINES", "12"))
SNIPPET_LEN        = int(os.getenv("ATRRIC_SNIPPET", "300"))
API_BASE           = os.getenv("ATRRIC_API_BASE")
API_KEY            = os.getenv("ATRRIC_API_KEY") or os.getenv("ILMU_API_KEY") or os.getenv("OPENAI_API_KEY") or os.getenv("GROQ_API_KEY")
MODEL              = os.getenv("ATRRIC_MODEL")
# ─────────────────────────────────────────────────────────

ROOT = Path(__file__).resolve().parent.parent
INDEX_DIR = ROOT / "tantivy_index"
GRAPH_FILE = ROOT / "graph.json"
CORPUS_FILE = ROOT / "corpus.json"


@dataclass
class Chunk:
    text: str
    title: str = ""
    source: str = ""
    score: float = 0.0


def _parse_txt(path):
    chunks = []
    try:
        raw = path.read_text(encoding="utf-8")
    except Exception:
        return chunks
    posts = re.split(r"^---\s*$", raw, flags=re.M)
    for i, post in enumerate(posts, 1):
        src = f"{path.parent.name}/{path.stem}#post{i}"
        title = ""
        for line in post.splitlines():
            s = line.strip()
            if not s:
                continue
            m = re.match(r"^(?:R:)+\s*(.*)$", s)
            if m:
                text = m.group(1).strip()
                if text:
                    chunks.append(Chunk(text=text, title=title, source=src))
                continue
            if s.startswith("OP:"):
                text = s[3:].strip()
                title = text[:60]
                if text:
                    chunks.append(Chunk(text=text, title=title, source=src))
    return chunks


def _load_records():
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


def _schema():
    b = tantivy.SchemaBuilder()
    b.add_text_field("text", stored=True)
    b.add_text_field("title", stored=True)
    b.add_text_field("source", stored=True)
    return b.build()


def _open_index():
    INDEX_DIR.mkdir(exist_ok=True)
    return tantivy.Index(_schema(), path=str(INDEX_DIR))


def _doc_first(doc, name):
    vals = doc.to_dict().get(name) or [""]
    return vals[0]


def _load_graph():
    if GRAPH_FILE.exists():
        try:
            return nx.node_link_graph(
                json.loads(GRAPH_FILE.read_text(encoding="utf-8")),
                directed=True, multigraph=True, edges="edges",
            )
        except Exception:
            pass
    return nx.MultiDiGraph()


def _save_graph(g):
    GRAPH_FILE.write_text(
        json.dumps(nx.node_link_data(g, edges="edges"), ensure_ascii=False),
        encoding="utf-8",
    )


def _get_client():
    if not MODEL:
        raise ValueError("ATRRIC_MODEL tidak ditetapkan. Sila set dalam .env")
    if not API_KEY:
        raise ValueError("Tiada API key. Set ILMU_API_KEY atau OPENAI_API_KEY dalam .env")
    kwargs = {"api_key": API_KEY}
    if API_BASE:
        kwargs["base_url"] = API_BASE
    return OpenAI(**kwargs)


def ingest(limit=0, graph=True):
    docs = _load_records()
    if limit:
        docs = docs[:limit]
    if not docs:
        raise RuntimeError("Tiada data di raw_data/")

    index = _open_index()
    writer = index.writer()
    for c in docs:
        writer.add_document(tantivy.Document(text=c.text, title=c.title, source=c.source))
    writer.commit()
    index.reload()
    CORPUS_FILE.write_text(
        json.dumps([c.__dict__ for c in docs], ensure_ascii=False), encoding="utf-8"
    )
    print(f"[ingest] {len(docs)} komen masuk index Tantivy.")

    g = _load_graph()
    if graph:
        client = _get_client()
        cap = min(len(docs), INGEST_CAP)
        for start in range(0, cap, BATCH_SIZE):
            chunk_docs = docs[start:start + BATCH_SIZE]
            blob = "\n".join(
                f"[{start+j}] {c.text[:SNIPPET_LEN]}" for j, c in enumerate(chunk_docs)
            )
            prompt = (
                "Extract entities and relations from these Malaysian social comments. "
                'Return ONLY JSON: {"entities":[{"name","type"}],'
                '"relations":[{"from","to","rel"}]}. Types: PERSON,ORG,PRODUCT,POLICY,PLACE,SLANG.\n\n'
                + blob
            )
            try:
                resp = client.chat.completions.create(
                    model=MODEL,
                    messages=[{"role": "user", "content": prompt}],
                    max_tokens=MAX_TOKENS_INGEST,
                    temperature=TEMPERATURE,
                )
                out = json.loads(re.search(r"\{.*\}", resp.choices[0].message.content, re.S).group(0))
            except Exception as e:
                print(f"[ingest] batch {start} fail: {e}")
                continue
            for ent in out.get("entities", []):
                name = str(ent.get("name", "")).strip()
                if name:
                    g.add_node(name, type=ent.get("type", "ENTITY"))
            for rel in out.get("relations", []):
                a, b = str(rel.get("from", "")).strip(), str(rel.get("to", "")).strip()
                if a and b:
                    g.add_edge(a, b, relation=rel.get("rel", "related_to"), source=chunk_docs[0].source)
            print(f"[ingest] graph batch {start} OK")
        _save_graph(g)
    print(f"[ingest] graph: {g.number_of_nodes()} node, {g.number_of_edges()} edge.")
    return len(docs)


class RAG:
    def __init__(self):
        self._index = _open_index()
        self._index.reload()
        self._graph = _load_graph()
        self._client = _get_client()

    def _search(self, q, limit):
        searcher = self._index.searcher()
        query = self._index.parse_query(q, ["text", "title"])
        hits = searcher.search(query, limit).hits
        return [
            Chunk(text=_doc_first(searcher.doc(addr), "text"),
                  title=_doc_first(searcher.doc(addr), "title"),
                  source=_doc_first(searcher.doc(addr), "source"),
                  score=float(score))
            for score, addr in hits
        ]

    def retrieve(self, question, limit=None):
        k = limit or RETRIEVAL_TOP_K
        rq = route_query(question)
        chunks = self._search(rq, k)
        seen = {c.text for c in chunks}
        if rq != question:  # phrase mode = abstention; skip entity substring expansion
            return chunks[:k * 2]
        ql = question.lower()
        seeds = [n for n in self._graph.nodes if _ent_hit(n, ql)][:GRAPH_SEEDS]
        for seed in seeds:
            nbrs = list(set(self._graph.successors(seed)) |
                        set(self._graph.predecessors(seed)))[:GRAPH_NEIGHBORS]
            if not nbrs:
                continue
            q2 = " OR ".join(f'"{n}"' for n in nbrs)
            for c in self._search(q2, k):
                if c.text not in seen:
                    seen.add(c.text)
                    chunks.append(c)
        return chunks[:k * 2]

    def graph_context(self, question):
        lines = []
        ql = question.lower()
        for seed in [n for n in self._graph.nodes if _ent_hit(n, ql)][:GRAPH_SEEDS]:
            # Successors
            for nbr in list(self._graph.successors(seed))[:GRAPH_SUCC_LIMIT]:
                edge_data = self._graph.get_edge_data(seed, nbr)
                if edge_data:
                    for key, info in edge_data.items():
                        rel = info.get('relation', 'related_to')
                        lines.append(f"{seed} —{rel}→ {nbr}")
            # Predecessors
            for nbr in list(self._graph.predecessors(seed))[:GRAPH_SEEDS]:
                lines.append(f"{nbr} —related_to→ {seed}")
        return "\n".join(lines[:GRAPH_LINES])


_RAG = None

_ENT_RE = {}

def _ent_hit(name, ql):
    """Word-boundary match untuk entity seed — elak 'ikan' seed dari 'pendidikan'."""
    pat = _ENT_RE.get(name)
    if pat is None:
        pat = re.compile(r"\b" + re.escape(name.lower()) + r"\b")
        _ENT_RE[name] = pat
    return pat.search(ql) is not None


def _get_rag():
    global _RAG
    if _RAG is None:
        _RAG = RAG()
    return _RAG


_LEX = None
_LEX_STOP = set("""yang di ke dari pada untuk dengan adalah ini itu dan atau tapi serta dalam
kepada sebagai oleh kerana maka jika tidak bukan tiada ada saya kamu kita mereka dia
aku kau anda kami akan telah sudah boleh perlu harus sangat lebih paling lagi pun
the a an of to in for on with is are was were be been it its this that these those
and or but as at by from not no yes have has had do does did will would can could
i you he she we they me my your our their them his her""".split())

def _lex_tokens(t):
    return {w for w in re.findall(r"[a-z0-9]{3,}", t.lower()) if w not in _LEX_STOP}

def _lex_load():
    """Lazy-load graph lexical + silver sekali. Fallback None jika tiada/desync."""
    global _LEX
    if _LEX is not None:
        return _LEX
    root = Path(__file__).resolve().parent.parent
    gf, sf = root / "graph_lexical.json", root / "silver_data/comments.jsonl"
    if not gf.exists() or not sf.exists():
        _LEX = {"F": None}; return _LEX
    rows = [json.loads(l) for l in sf.read_text(encoding="utf-8").splitlines() if l.strip()]
    F = nx.node_link_graph(json.loads(gf.read_text(encoding="utf-8")),
                           directed=False, multigraph=False, edges="edges")
    if F.number_of_nodes() != len(rows):
        _LEX = {"F": None}; return _LEX
    _LEX = {"F": F, "rows": rows, "tsets": [_lex_tokens(r["text"]) for r in rows]}
    return _LEX

def _lex_expand(q, exclude_texts, cap=3, alpha=0.85, tol=1e-6, max_iter=100):
    """PPR pure-python (salinan verbatim thicken_graph/eval v2). Pulangkan doc
    NONSEED (tak sebut token query) yang bukan dalam BM25 chunks, ikut score."""
    if route_query(q) != q:
        return []  # phrase mode: abstention, tiada expansion
    L = _lex_load(); F = L.get("F")
    if F is None:
        return []
    rows, tsets = L["rows"], L["tsets"]
    qt = _lex_tokens(q)
    if not qt:
        return []
    nodes = list(F.nodes); idx = {n: i for i, n in enumerate(nodes)}
    seeds = [n for n in nodes if tsets[F.nodes[n]["idx"]] & qt]
    if not seeds:
        return []
    N = len(nodes); p = [0.0] * N
    for sd in seeds: p[idx[sd]] = 1.0 / len(seeds)
    out = [[] for _ in range(N)]
    for u, v, d in F.edges(data=True):
        w = d["weight"]; out[idx[u]].append((idx[v], w)); out[idx[v]].append((idx[u], w))
    for i in range(N):
        t = sum(w for _, w in out[i])
        if t > 0: out[i] = [(j, w / t) for j, w in out[i]]
    x = p[:]
    for _ in range(max_iter):
        nxt = [(1 - alpha) * pv for pv in p]; dang = 0.0
        for i in range(N):
            xi = x[i]
            if xi == 0.0: continue
            if not out[i]: dang += xi; continue
            for j, w in out[i]: nxt[j] += alpha * xi * w
        if dang:
            dm = alpha * dang
            for j in range(N): nxt[j] += dm * p[j]
        diff = sum(abs(a - b) for a, b in zip(nxt, x)); x = nxt
        if diff < tol: break
    seedset = set(seeds); res = []
    for i in sorted(range(N), key=lambda i: -x[i]):
        n = nodes[i]
        if n in seedset: continue
        r = rows[F.nodes[n]["idx"]]
        if r["text"] in exclude_texts: continue
        res.append({"text": r["text"], "file": r["file"], "source": r["source"], "score": x[i]})
        if len(res) >= cap: break
    return res


_ROUTER = None

def _lex_tokens_ordered(t):
    seen, out = set(), []
    for w in re.findall(r"[a-z0-9]{3,}", t.lower()):
        if w not in _LEX_STOP and w not in seen:
            seen.add(w); out.append(w)
    return out

def _router_stats():
    """df + tsets dari silver (corpus-feature, RCT-MARS-style). Lazy, cached."""
    global _ROUTER
    if _ROUTER is not None:
        return _ROUTER
    L = _lex_load()
    tsets = L.get("tsets", [])
    df = {}
    for ts in tsets:
        for w in ts:
            df[w] = df.get(w, 0) + 1
    _ROUTER = {"df": df, "tsets": tsets}
    return _ROUTER

def route_query(q):
    """Router v2 coverage-aware: PHRASE hanya bila OR pasti noise (active-harm).
    OR kekal bila partial match berguna. Fallback OR bila stats tiada."""
    toks = _lex_tokens_ordered(q)
    if len(toks) <= 1:
        return q
    R = _router_stats()
    if not R["tsets"]:
        return q
    df = R["df"]
    zero = [t for t in toks if df.get(t, 0) == 0]
    if not zero:
        return q
    rest = [t for t in toks if df.get(t, 0) > 0]
    if len(rest) < 2:
        return '"' + " ".join(toks) + '"'
    restset = set(rest)
    cov = sum(1 for ts in R["tsets"] if len(ts & restset) >= 2)
    if cov == 0:
        return '"' + " ".join(toks) + '"'
    return q


def answer_question(q: str, top_k: int = None) -> dict:
    if not q or not q.strip():
        raise ValueError("Query kosong")

    rag = _get_rag()
    chunks = rag.retrieve(q, limit=top_k)
    context = "".join(f"- [{c.source}] {c.text}\n" for c in chunks)
    sources = list(dict.fromkeys(c.title or c.source for c in chunks if c.title or c.source))
    exp_docs = _lex_expand(q, {c.text for c in chunks}, cap=3)
    if exp_docs:
        context += "\nPEMBANGUNAN GRAPH (doc berkait, tanpa token query):\n"
        context += "".join(f"- [{d['source']}] {d['text']}\n" for d in exp_docs)
    if not chunks and not exp_docs:
        context = "(TIADA dokumen relevan dalam korpus untuk soalan ini. Jawab jujur bahawa data tiada; jangan reka fakta atau sumber.)\n"
    graph_text = "" if route_query(q) != q else rag.graph_context(q)
    graph_block = f"\nHUBUNGAN ENTITI:\n{graph_text}\n" if graph_text else ""

    prompt = f"""DATA RAG:
{context}
{graph_block}TUGASAN: {q}

ARAHAN: Tulis analisa 2 perenggan biasa. JANGAN guna nombor/bullet. Padat, ringkas, tamat noktah."""

    resp = rag._client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=MAX_TOKENS_ANSWER,
        temperature=TEMPERATURE,
    )
    return {"answer": resp.choices[0].message.content, "sources": sources,
            "expansion": [d["file"] for d in exp_docs]}