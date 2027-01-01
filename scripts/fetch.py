#!/usr/bin/env python3
"""Bronze layer: fetch raw data from sources using mature wrappers."""
import json
import subprocess
from pathlib import Path
from datetime import datetime

def fetch_youtube(video_url: str, limit: int = 500, timeout: int = 300) -> list[dict]:
    """Fetch YouTube comments via yt-dlp (pure Python, no C-extensions)."""
    cmd = [
        "yt-dlp",
        "--skip-download",
        "--write-comments",
        # "--max-comments", str(limit),  # removed: yt-dlp 2026 tiada flag ni
        "-j",
        video_url
    ]
    
    print(f"Fetching comments (limit={limit}, timeout={timeout}s)...")
    
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        
        if out.returncode != 0:
            print(f"⚠ yt-dlp warning: {out.stderr[:200]}")
        
        if not out.stdout.strip():
            print("⚠ No output from yt-dlp")
            return []
        
        data = json.loads(out.stdout)
        comments = []
        
        for c in data.get("comments", []):
            if c.get("is_submitter"):
                continue
            
            comments.append({
                "text": c.get("text", ""),
                "author": c.get("author", "unknown"),
                "likes": c.get("like_count", 0),
                "time": c.get("timestamp"),
                "source": video_url,
                "cid": c.get("id"),
            })
            
            if len(comments) >= limit:
                break
        
        return comments
        
    except subprocess.TimeoutExpired:
        print(f"⚠ Timeout after {timeout}s")
        return []
    except json.JSONDecodeError as e:
        print(f"⚠ JSON parse error: {e}")
        return []
    except Exception as e:
        print(f"⚠ Unexpected error: {e}")
        return []

def fetch_reddit(subreddit: str, limit: int = 100) -> list[dict]:
    """Fetch Reddit comments using PRAW wrapper."""
    import praw
    
    reddit = praw.Reddit(
        client_id="YOUR_CLIENT_ID",
        client_secret="YOUR_CLIENT_SECRET",
        user_agent="ATRRIC/0.1"
    )
    
    comments = []
    for submission in reddit.subreddit(subreddit).hot(limit=limit):
        submission.comments.replace_more(limit=0)
        for comment in submission.comments.list():
            comments.append({
                "text": comment.body,
                "author": str(comment.author) if comment.author else "deleted",
                "likes": comment.score,
                "time": datetime.fromtimestamp(comment.created_utc).isoformat(),
                "source": submission.url
            })
    
    return comments

def main():
    """Test with actual Malaysian Gen Z discourse content."""
    output_dir = Path("raw_data") / "yt"
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Test videos - actual Malaysian discourse
    test_videos = [
        # SPM Bocor 2026 (batch pertama — korban calon)
        ("https://youtu.be/iFnIemfBAA0?si=nlNyrs4dT1kS0RW9", "spm_bocor_2026"),
    ]
    
    for video_url, label in test_videos:
        print(f"\nFetching: {label}")
        comments = fetch_youtube(video_url, limit=1000, timeout=600)
        
        if comments:
            output_file = output_dir / f"{label}_{datetime.now():%Y%m%d_%H%M%S}.json"
            output_file.write_text(json.dumps(comments, indent=2, ensure_ascii=False))
            print(f"✓ {len(comments)} comments → {output_file}")
        else:
            print(f"✗ No comments for {label}")

if __name__ == "__main__":
    main()
