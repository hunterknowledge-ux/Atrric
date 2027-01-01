#!/usr/bin/env python3
"""json_to_txt.py — convert yt-dlp JSON output to NOTE.md txt format.
Input: raw_data/*.json (output from fetch.py)
Output: raw_data/youtube/{label}.txt
Rules: flatten all comments as R:, filter spam/emoji-only, strip username."""
import json
import re
from pathlib import Path

def is_emoji_only(text):
    """Check if text is only emoji (no alphanumeric)."""
    cleaned = re.sub(r'\W+', '', text)
    return len(cleaned) == 0

def clean_text(text):
    """Strip username, non-breaking space, extra whitespace."""
    # Remove zero-width chars (split() tak buang \u200b)
    text = re.sub(r'[​-‏﻿]', '', text)
    # Remove @username mentions (hyphen+dot included; terminal punctuation kept)
    text = re.sub(r'@[\w-]+(?:\.[\w-]+)*', '', text)
    # Replace non-breaking space with regular space
    text = text.replace('\xa0', ' ')
    # Normalize whitespace
    text = ' '.join(text.split())
    return text.strip()

def main():
    raw_dir = Path('raw_data')
    youtube_dir = raw_dir / 'youtube'
    youtube_dir.mkdir(exist_ok=True)
    
    jsons = sorted(list((raw_dir / 'yt').glob('*.json')) + list(raw_dir.glob('*.json')),
                 key=lambda p: p.stat().st_mtime, reverse=True)
    if not jsons:
        print('TIADA JSON dalam raw_data/')
        return
    
    for jp in jsons:
        print(f'\nProcessing: {jp.name}')
        data = json.loads(jp.read_text(encoding='utf-8'))
        
        if not isinstance(data, list):
            print(f'  SKIP: bukan list')
            continue
        
        # Extract label from filename (spm_bocor_2026_20270101_184543.json -> spm_bocor_2026)
        label = '_'.join(jp.stem.split('_')[:2])  # first 2 parts
        
        # Filter and clean
        cleaned = []
        for c in data:
            text = c.get('text', '')
            if len(text) < 10:
                continue  # too short
            if is_emoji_only(text):
                continue  # emoji-only spam
            cleaned.append(clean_text(text))
        
        print(f'  {len(data)} total -> {len(cleaned)} after filter')
        
        # Write txt in NOTE.md format
        out_path = youtube_dir / f'{label}.txt'
        with open(out_path, 'w', encoding='utf-8') as f:
            for i, text in enumerate(cleaned, 1):
                f.write(f'[Post {i}]\n')
                f.write(f'R: {text}\n')
                f.write('---\n')
        
        print(f'  Wrote: {out_path}')

if __name__ == '__main__':
    main()
