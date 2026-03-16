#!/usr/bin/env python3
"""
process_grammar_pairs.py — Merge + deduplicate grammar pairs → processed output
Input:  grammar_pairs/raw/*/
Output: grammar_pairs/processed/*.json
"""

import json
import uuid
from pathlib import Path
from tqdm import tqdm

RAW_DIR = Path(__file__).parent.parent / "grammar_pairs" / "raw"
OUT_DIR = Path(__file__).parent.parent / "grammar_pairs" / "processed"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def load_all_pairs():
    pairs = []
    for subdir in sorted(RAW_DIR.iterdir()):
        if not subdir.is_dir():
            continue
        files = list(subdir.glob("*.json"))
        for fp in files:
            try:
                with open(fp, encoding="utf-8") as f:
                    pairs.append(json.load(f))
            except Exception:
                continue
        print(f"  Loaded {len(files):,} files from {subdir.name}")
    return pairs


def deduplicate(pairs):
    seen = set()
    result = []
    for p in pairs:
        key = (p.get("incorrect", "").lower().strip(), p.get("correct", "").lower().strip())
        if key in seen or key[0] == key[1]:
            continue
        seen.add(key)
        result.append(p)
    return result


def main():
    print("=" * 60)
    print("Phase B: Processing Grammar Pairs")
    print("=" * 60)

    print("Loading raw pairs...")
    all_pairs = load_all_pairs()
    print(f"Total raw: {len(all_pairs):,}")

    print("Deduplicating...")
    pairs = deduplicate(all_pairs)
    print(f"After dedup: {len(pairs):,}")

    # Clear old processed files
    for f in OUT_DIR.glob("*.json"):
        f.unlink()

    print(f"Saving to {OUT_DIR} ...")
    for i, pair in enumerate(tqdm(pairs, desc="saving")):
        pair["id"] = str(uuid.uuid4())  # Refresh UUID
        fp = OUT_DIR / f"{i:06d}.json"
        with open(fp, "w", encoding="utf-8") as f:
            json.dump(pair, f, ensure_ascii=False)

    print()
    print(f"✅ Saved {len(pairs):,} grammar pairs to {OUT_DIR}")
    print(f"   Target was 2,000+ pairs")
    if len(pairs) >= 2000:
        print("   ✅ TARGET MET")
    else:
        print(f"   ⚠️  BELOW TARGET — have {len(pairs)}, need 2,000+")

    # Summary by source
    by_source = {}
    for p in pairs:
        src = p.get("source_dataset", "unknown")
        by_source[src] = by_source.get(src, 0) + 1
    print("\nBy source:")
    for src, cnt in sorted(by_source.items(), key=lambda x: -x[1]):
        print(f"  {src}: {cnt:,}")


if __name__ == "__main__":
    main()
