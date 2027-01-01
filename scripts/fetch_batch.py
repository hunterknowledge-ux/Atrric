#!/usr/bin/env python3
"""fetch_batch.py — automate fetch+convert+rebuild untuk multiple videos.
Baca scripts/videos.txt (format: URL<TAB>label), fetch semua, convert, run rebuild.
--skip-fetch: skip fetch loop, hanya run converter + rebuild atas JSON sedia ada (test orchestration).
Error handling: satu video failed tak block yang lain. Idempotent: run berulang = overwrite txt sama."""
import sys, subprocess, json
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent))
from fetch import fetch_youtube  # pure function, return list[dict] (gegen 1a line 8)

def parse_videos(path):
    videos = []
    for line in path.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        parts = line.split('\t')
        if len(parts) != 2:
            print(f"WARN: skip line (perlu URL<TAB>label): {line}")
            continue
        videos.append((parts[0], parts[1]))
    return videos

def main():
    skip_fetch = '--skip-fetch' in sys.argv
    videos_file = Path("scripts/videos.txt")
    if not videos_file.exists():
        print(f"ERROR: {videos_file} tak wujud. Create: <url>\\t<label>")
        sys.exit(1)

    videos = parse_videos(videos_file)
    print(f"videos.txt: {len(videos)} entry")

    if not skip_fetch:
        print(f"\n=== FETCH ({len(videos)} videos) ===")
        out_dir = Path("raw_data") / "yt"
        out_dir.mkdir(parents=True, exist_ok=True)
        fetched, failed = 0, []
        for url, label in videos:
            print(f"\n{label}: {url}")
            try:
                comments = fetch_youtube(url, limit=1000, timeout=600)
                ts = datetime.now().strftime("%Y%m%d_%H%M%S")
                json_path = out_dir / f"{label}_{ts}.json"
                json_path.write_text(json.dumps(comments, indent=2, ensure_ascii=False), encoding='utf-8')
                print(f"  OK {len(comments)} comments -> {json_path}")
                fetched += 1
            except Exception as e:
                print(f"  FAIL: {e}")
                failed.append(label)
        print(f"\nFetch summary: {fetched}/{len(videos)} berjaya")
        if failed:
            print(f"Failed: {', '.join(failed)}")
    else:
        print("\n=== SKIP FETCH (test orchestration atas JSON sedia ada) ===")

    print("\n=== CONVERT (json -> txt) ===")
    r = subprocess.run([sys.executable, "scripts/json_to_txt.py"], capture_output=True, text=True)
    print(r.stdout)
    if r.returncode != 0:
        print(f"ERROR: converter failed\n{r.stderr}")
        sys.exit(1)

    print("\n=== REBUILD (curate -> ingest -> thicken -> harness) ===")
    r = subprocess.run([sys.executable, "scripts/rebuild.py"], capture_output=True, text=True)
    print(r.stdout)
    if r.returncode != 0:
        print(f"ERROR: rebuild failed\n{r.stderr}")
        sys.exit(1)

    print("\n=== BATCH COMPLETE ===")

if __name__ == '__main__':
    main()
