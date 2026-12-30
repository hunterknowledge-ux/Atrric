# ATRRIC

**Sovereign RAG & market intelligence engine for Malaysian Gen Z discourse.**

[![Python](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow)](LICENSE)

ATRRIC turns real Malaysian public conversations — threads, comments, code-switched
Malay/English/Manglish — into source-attributed answers and market intelligence reports.
The goal: intelligence that runs on hardware you already own, keeps data under your
control, and does not require a vector database. Retrieval is BM25 (Tantivy) plus an
entity graph (NetworkX); generation is any OpenAI-compatible LLM — a Malaysian API
provider, or a local model.

Built and verified entirely on a phone, in Termux.

---

## Quickstart

### On a phone (Termux)

```bash
pkg install python git
git clone https://github.com/hunterknowledge-ux/Atrric.git
cd Atrric
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env    # then edit .env (see below)
python -m atrric ingest
python -m atrric ask "kenapa PTPTN jadi isu panas di Malaysia?"
```

If a dependency needs compiling on Termux: `pkg install rust binutils`, then
`export CARGO_BUILD_JOBS=1`. Close other apps during install.

### On a PC

```bash
git clone https://github.com/hunterknowledge-ux/Atrric.git
cd Atrric
pip install -r requirements.txt
cp .env.example .env
python -m atrric ingest
python -m atrric ask "kenapa PTPTN jadi isu panas di Malaysia?"
```

### Configure (.env)

```env
ATRRIC_MODEL=ilmu-glm-5.3-flash
ATRRIC_API_BASE=https://api.ilmu.ai/v1
ILMU_API_KEY=your_key_here
```

Any OpenAI-compatible endpoint works. For a fully local setup with Ollama:

```env
ATRRIC_MODEL=llama3.2
ATRRIC_API_BASE=http://localhost:11434/v1
OPENAI_API_KEY=local
```

Useful flags: `ingest --no-graph` builds the lexical index without LLM calls
(offline, fast). `python -m atrric status` shows index and graph size.

---

## Example

Real output, from the sample data in `raw_data/`:

```text
$ python -m atrric ask "kenapa PTPTN jadi isu panas di Malaysia?"

PTPTN menjadi isu panas di Malaysia kerana ia melibatkan beban hutang
pelajaran yang dipikul oleh anak muda seawal usia mula kerjaya. Ramai
lepasan SPM terpaksa berhutang untuk menyambung pengajian ke peringkat
degree, dan isu ini diperkukuh oleh realiti bahawa pendidikan tinggi
tidak menjamin kesejahteraan hidup. ...

SUMBER: Buat apa sambung belajar? Tak dapat kerja pun! [S1:E6],
[S03:E69] Lepasan SPM: Sambung belajar, kerja atau jadi cont,
[S03:E65] Ramai tak nak bayar PTPTN, kesan buruk jangka panjang
```

Every answer ships with the chunks it came from.

---

## How it works

1. **Ingest** — parses `raw_data/` (thread `.txt`, comment `.json`) into chunks.
   Tantivy builds a BM25 index; an LLM extracts entities and relations into a
   NetworkX graph.
2. **Retrieve** — BM25 search, expanded through graph neighbours of entities
   mentioned in the question.
3. **Generate** — the assembled context goes to your configured LLM; the answer
   returns with sources.

No embeddings. No vector database.

---

## Beyond ask

```bash
python -m analytics run     # sentiment / topic / entity pipeline -> analytics_out/
python -m report --yes      # HTML + Markdown report (run analytics first)
python frontend/server.py   # local web UI + JSON API at http://localhost:8000
```

---

## Status & limitations

Verified end-to-end on Android/Termux (Python 3.14, ARM64): 174 comments indexed,
a 100-node entity graph, answers with attribution. Working toward v0.1.0.

Published openly so you can calibrate expectations:

- Retrieval is local; **generation is an API call by default**. Use a local
  endpoint (e.g. Ollama) for fully offline operation.
- Offline test suite (9 tests): retrieval, graph recall, routing. No benchmarked evaluation yet.
- Graph quality depends on the extraction model.

---

## What ATRRIC is not

- **A hosted product.** You deploy and run it yourself, on your own infrastructure.
- **An LLM provider.** ATRRIC orchestrates models; it does not train or host its own.
- **A general-purpose chatbot.** It is purpose-built for structured market intelligence.
- **A drop-in replacement for anything.** It is a focused tool, not a platform.

---

## License

MIT. See [LICENSE](LICENSE).
