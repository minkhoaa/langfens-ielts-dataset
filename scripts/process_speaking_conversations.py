#!/usr/bin/env python3
"""
process_speaking_conversations.py — Merge + deduplicate speaking conversations → processed output
Input:  speaking_conversations/raw/*/
Output: speaking_conversations/processed/*.json
"""

import json
import uuid
from pathlib import Path
from tqdm import tqdm

RAW_DIR = Path(__file__).parent.parent / "speaking_conversations" / "raw"
OUT_DIR = Path(__file__).parent.parent / "speaking_conversations" / "processed"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def load_all_conversations():
    convs = []
    for subdir in sorted(RAW_DIR.iterdir()):
        if not subdir.is_dir():
            continue
        files = list(subdir.glob("*.json"))
        for fp in files:
            try:
                with open(fp, encoding="utf-8") as f:
                    convs.append(json.load(f))
            except Exception:
                continue
        print(f"  Loaded {len(files):,} files from {subdir.name}")
    return convs


def deduplicate(convs):
    """Deduplicate by first turn text."""
    seen = set()
    result = []
    for c in convs:
        turns = c.get("turns", [])
        if not turns:
            continue
        key = turns[0].get("text", "").lower().strip()[:80]
        if key in seen:
            continue
        seen.add(key)
        result.append(c)
    return result


def main():
    print("=" * 60)
    print("Phase C: Processing Speaking Conversations")
    print("=" * 60)

    print("Loading raw conversations...")
    all_convs = load_all_conversations()
    print(f"Total raw: {len(all_convs):,}")

    print("Deduplicating...")
    convs = deduplicate(all_convs)
    print(f"After dedup: {len(convs):,}")

    # Clear old processed files
    for f in OUT_DIR.glob("*.json"):
        f.unlink()

    print(f"Saving to {OUT_DIR} ...")
    for i, conv in enumerate(tqdm(convs, desc="saving")):
        conv["id"] = str(uuid.uuid4())
        fp = OUT_DIR / f"{i:06d}.json"
        with open(fp, "w", encoding="utf-8") as f:
            json.dump(conv, f, ensure_ascii=False)

    print()
    print(f"✅ Saved {len(convs):,} conversations to {OUT_DIR}")
    if len(convs) >= 2000:
        print("   ✅ TARGET MET (2,000+)")
    else:
        print(f"   ⚠️  BELOW TARGET — have {len(convs)}, need 2,000+")

    # Stats
    by_source, by_topic, by_part = {}, {}, {}
    turn_counts = []
    for c in convs:
        for k, d in [("source_dataset", by_source), ("topic", by_topic), ("ielts_part", by_part)]:
            v = c.get(k, "unknown")
            d[v] = d.get(v, 0) + 1
        turn_counts.append(c.get("turn_count", 0))

    print("\nBy source:")
    for k, v in sorted(by_source.items(), key=lambda x: -x[1]):
        print(f"  {k}: {v:,}")
    print("\nBy topic:")
    for k, v in sorted(by_topic.items(), key=lambda x: -x[1]):
        print(f"  {k}: {v:,}")
    print(f"\nAvg turns: {sum(turn_counts)/len(turn_counts):.1f}" if turn_counts else "")


if __name__ == "__main__":
    main()
