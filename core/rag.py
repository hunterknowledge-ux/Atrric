"""
core/rag.py — Enjin perisikan ATRRIC (v4: vectorless).

Tantivy  = lexical BM25 laju (Rust, disk-backed, skala juta doc).
NetworkX = graph entity/hubungan (perisikan, multi-hop, attribution).
IlmuLLM  = extract entity/relation + jana jawapan.

Format data (.txt) ikut raw_data/NOTE.md:
  [Post n] / OP: / R: / R:R: / pemisah ---
TIADA vector, TIADA embedding, TIADA numpy.
Contract awam kekal: answer_question(q, top_k) -> {"answer", "sources"}.
"""

import json
import re
from dataclasses import dataclass
from pathlib import Path

import networkx as nx
import tantivy

ROOT = Path(__file__).resolve().parent.parent
INDEX_DIR = ROOT / "tantivy_index"
GRAPH_FILE = ROOT / "graph.json"
CORPUS_FILE = ROOT / "corpus.json"

TEXT_KEYS = ["text", "content", "comment", "body", "message", "full_text"]
TITLE_KEYS = ["title", "video_title", "post_title"]
SRC_KEYS = ["source", "url", "video_id", "id"]
TS_KEYS = ["ts", "timestamp", "created_at", "date"]


@dataclass
class Chunk:
    text: str
    title: str = ""
    source: str = ""
    ts: str = ""
    score: float = 0.0


def _first(rec, keys, default=""):
    for k in keys:
        v = rec.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return default


def _parse_txt(path):
    """Parse format raw_data/NOTE.md: [Post n], OP:, R:, R:R:, pemisah ---."""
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
    """Baca raw_data/ (.txt ikut NOTE.md + .json tolerant)."""
    docs = []
    folders = [ROOT / "raw_data", ROOT / "threads", ROOT / "youtube"]
    for folder in folders:
        if not folder.exists():
            continue
        for path in sorted(folder.rglob("*")):
            if path.suffix.lower() == ".txt":
                docs.extend(_parse_txt(path))
            elif path.suffix.lower() == ".json":
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                except Exception:
                    continue
                if isinstance(data, dict):
                    for key in ("comments", "posts", "items", "data", "messages"):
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
                    text = _first(rec, TEXT_KEYS)
                    if not text:
                        continue
                    docs.append(Chunk(
                        text=text,
                        title=_first(rec, TITLE_KEYS),
                        source=_first(rec, SRC_KEYS, path.name),
                        ts=_first(rec, TS_KEYS),
                    ))
    return docs


def _schema():
    b = tantivy.SchemaBuilder()
    b.add_text_field("text", stored=True)
    b.add_text_field("title", stored=True)
    b.add_text_field("source", stored=True)
    b.add_text_field("ts", stored=True)
    return b.build()


def _open_index():
    INDEX_DIR.mkdir(exist_ok=True)
    return tantivy.Index(_schema(), path=str(INDEX_DIR))


def _doc_first(doc, name):
    d = doc.to_dict()
    vals = d.get(name) or [""]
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


def _extract_json(blob):
    blob = blob.strip()
    blob = re.sub(r"^```[a-z]*\s*|\s*```$", "", blob)
    m = re.search(r"\{.*\}", blob, re.S)
    if not m:
        return {}
    try:
        return json.loads(m.group(0))
    except Exception:
        return {}


def ingest(limit=0, graph=True):
    """Bina index lexical (+ graph optional). Jalan offline jika --no-graph."""
    docs = _load_records()
    if limit:
        docs = docs[:limit]
    if not docs:
        raise RuntimeError("Tiada data di raw_data/ — letak .txt/.json dulu.")

    index = _open_index()
    writer = index.writer()
    for c in docs:
        writer.add_document(tantivy.Document(
            text=c.text, title=c.title, source=c.source, ts=c.ts,
        ))
    writer.commit()
    index.reload()
    CORPUS_FILE.write_text(
        json.dumps([c.__dict__ for c in docs], ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"[ingest] {len(docs)} komen masuk index Tantivy.")

    g = _load_graph()
    if graph:
        try:
            from core.ilmu_llm import IlmuLLM
            llm = IlmuLLM()
        except Exception as e:
            print(f"[ingest] Graph skip (LLM tak sẵn: {e})")
            return len(docs)
        batch = 10
        cap = min(len(docs), 100)
        for start in range(0, cap, batch):
            chunk_docs = docs[start:start + batch]
            blob = "\n".join(f"[{start + j}] {c.text[:300]}" for j, c in enumerate(chunk_docs))
            prompt = (
                "Extract entities and relations from these Malaysian social comments. "
                'Return ONLY JSON: {"entities":[{"name","type"}],'
                '"relations":[{"from","to","rel"}]}. Types: PERSON,ORG,PRODUCT,POLICY,PLACE,SLANG.\n\n'
                + blob
            )
            try:
                out = _extract_json(llm.generate(prompt, max_tokens=1200, temperature=0.0))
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
                    g.add_edge(a, b, relation=rel.get("rel", "related_to"),
                               source=chunk_docs[0].source)
            print(f"[ingest] graph batch {start} OK")
        _save_graph(g)
    print(f"[ingest] graph: {g.number_of_nodes()} node, {g.number_of_edges()} edge.")
    return len(docs)


class RAG:
    """High-level RAG interface untuk ATRRIC (vectorless)."""

    def __init__(self, graph=None, llm=None):
        self._index = _open_index()
        self._index.reload()
        self._graph = graph if graph is not None else _load_graph()
        if llm is None:
            from core.ilmu_llm import IlmuLLM
            llm = IlmuLLM()
        self._llm = llm

    def _search(self, q, limit):
        searcher = self._index.searcher()
        query = self._index.parse_query(q, ["text", "title"])
        hits = searcher.search(query, limit).hits
        out = []
        for score, addr in hits:
            doc = searcher.doc(addr)
            out.append(Chunk(
                text=_doc_first(doc, "text"),
                title=_doc_first(doc, "title"),
                source=_doc_first(doc, "source"),
                ts=_doc_first(doc, "ts"),
                score=float(score),
            ))
        return out

    def _graph_seeds(self, q):
        ql = q.lower()
        return [n for n in self._graph.nodes if n.lower() in ql][:5]

    def retrieve(self, question: str, limit: int | None = None):
        """Lexical BM25 + graph expansion. Return list of Chunk."""
        k = limit or 4
        chunks = self._search(question, k)
        seen = {c.text for c in chunks}
        for seed in self._graph_seeds(question):
            nbrs = list(set(self._graph.successors(seed)) |
                        set(self._graph.predecessors(seed)))[:8]
            if not nbrs:
                continue
            q2 = " OR ".join('"' + n.replace('"', '') + '"' for n in nbrs)
            for c in self._search(q2, k):
                if c.text not in seen:
                    seen.add(c.text)
                    chunks.append(c)
        return chunks[: k * 2]

    def graph_context(self, question: str) -> str:
        lines = []
        for seed in self._graph_seeds(question):
            for nbr in list(self._graph.successors(seed))[:6]:
                for _, _, data in self._graph.edges(seed, nbr, data=True):
                    lines.append(f"{seed} —{data.get('relation', 'related_to')}→ {nbr}")
            for nbr in list(self._graph.predecessors(seed))[:6]:
                lines.append(f"{nbr} —related_to→ {seed}")
        return "\n".join(lines[:12])

    def search(self, question: str, synthesize: bool = True):
        from types import SimpleNamespace
        chunks = self.retrieve(question)
        if not synthesize:
            return SimpleNamespace(chunks=chunks)
        res = answer_question(question)
        return SimpleNamespace(answer=res["answer"], sources=res["sources"], chunks=chunks)

    def close(self):
        pass


_RAG_INSTANCE = None


def _get_rag():
    global _RAG_INSTANCE
    if _RAG_INSTANCE is None:
        from core.ilmu_llm import IlmuLLM
        _RAG_INSTANCE = RAG(llm=IlmuLLM())
    return _RAG_INSTANCE


def answer_question(q: str, top_k: int = 2) -> dict:
    """Entry point awam. Contract kekal: {"answer", "sources"}."""
    if not q or not q.strip():
        raise ValueError("Query kosong")

    rag = _get_rag()
    try:
        chunks = rag.retrieve(q, limit=top_k)
        context_text = ""
        sources = []
        for c in chunks:
            context_text += f"- [{c.source}] {c.text}\n"
            src = c.title or c.source
            if src and src not in sources:
                sources.append(src)

        graph_text = rag.graph_context(q)
        graph_block = f"\nHUBUNGAN ENTITI (graph):\n{graph_text}\n" if graph_text else ""

        final_prompt = f"""
DATA RAG (Gunakan ini sebagai bukti):
{context_text}
{graph_block}
TUGASAN:
{q}

ARAHAN KETAT:
1. Tulis analisa dalam bentuk 2 perenggan biasa (bukan senarai nombor).
2. JANGAN guna angka 1, 2, 3 atau bullet point.
3. Tulis padat dan ringkas. Pastikan ayat terakhir tamat dengan noktah.
"""
        answer = rag._llm.generate(final_prompt, max_tokens=2048)
        return {"answer": answer, "sources": sources}
    except Exception as e:
        raise RuntimeError(f"RAG pipeline failed: {e}") from e