"""atrric.py — CLI entry point. Guna: python -m atrric <ask|ingest|status>"""
import argparse
import json


def main():
    from core.env_loader import load_env
    load_env()

    p = argparse.ArgumentParser(prog="atrric")
    sub = p.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("ask", help="Tanya soalan, dapat jawapan + sumber")
    a.add_argument("question")
    a.add_argument("--top-k", type=int, default=4)

    i = sub.add_parser("ingest", help="Bina index dari raw_data/")
    i.add_argument("--no-graph", action="store_true", help="Skip extract entity (offline/pantas)")
    i.add_argument("--limit", type=int, default=0)

    sub.add_parser("status", help="Tunjuk saiz index & graph")
    args = p.parse_args()

    if args.cmd == "ingest":
        from core.rag import ingest
        ingest(limit=args.limit, graph=not args.no_graph)
    elif args.cmd == "status":
        from core.rag import CORPUS_FILE, GRAPH_FILE, _load_graph
        n = len(json.loads(CORPUS_FILE.read_text(encoding="utf-8"))) if CORPUS_FILE.exists() else 0
        g = _load_graph()
        print(f"corpus: {n} docs | graph: {g.number_of_nodes()} node, {g.number_of_edges()} edge")
    else:
        from core.rag import answer_question
        res = answer_question(args.question, top_k=args.top_k)
        print("\n" + res["answer"] + "\n")
        print("SUMBER:", ", ".join(res["sources"]) or "(tiada)")


if __name__ == "__main__":
    main()