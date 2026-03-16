#!/usr/bin/env python3
"""
audit_essays.py — Phân tích toàn bộ essays_clean/ cho Phase 2
Kiểm tra: band distribution, quality_tier, task_type, word_count, criteria completeness
"""

import json
import os
from collections import defaultdict, Counter
from pathlib import Path

ESSAYS_DIR = Path(__file__).parents[2] / "essays_clean"
OUTPUT_FILE = Path(__file__).parent / "output" / "essays_audit.json"


def audit_essays():
    files = list(ESSAYS_DIR.glob("*.json"))
    total = len(files)
    print(f"Scanning {total} files in {ESSAYS_DIR}...")

    band_dist = Counter()          # {5.0: 120, 5.5: 200, ...}
    quality_tier_dist = Counter()  # {scored: X, band_only: Y}
    task_type_dist = Counter()     # {TASK_1: X, TASK_2: Y}
    level_dist = Counter()         # {B2: X, C1: Y, ...}
    null_fields = Counter()        # fields with null values
    word_counts = []
    criteria_complete = 0          # all 4 criteria bands present
    criteria_feedback_present = 0  # at least 1 criteria_feedback not null

    errors = []

    for i, fp in enumerate(files):
        if i % 5000 == 0:
            print(f"  [{i}/{total}]")
        try:
            with open(fp, encoding="utf-8") as f:
                doc = json.load(f)
        except Exception as e:
            errors.append({"file": fp.name, "error": str(e)})
            continue

        # Band score
        band = doc.get("band_overall")
        if band is not None:
            # Round to nearest 0.5
            band_key = round(float(band) * 2) / 2
            band_dist[band_key] += 1
        else:
            null_fields["band_overall"] += 1

        # Quality tier
        qt = doc.get("quality_tier", "MISSING")
        quality_tier_dist[qt] += 1

        # Task type
        tt = doc.get("task_type", "MISSING")
        task_type_dist[tt] += 1

        # Level
        lv = doc.get("level", "MISSING")
        level_dist[lv] += 1

        # Word count
        wc = doc.get("word_count")
        if wc:
            word_counts.append(int(wc))
        else:
            null_fields["word_count"] += 1

        # Criteria bands completeness
        b_tr = doc.get("band_task_response")
        b_co = doc.get("band_coherence")
        b_lx = doc.get("band_lexical")
        b_gr = doc.get("band_grammar")
        if all(v is not None for v in [b_tr, b_co, b_lx, b_gr]):
            criteria_complete += 1
        for field, val in [
            ("band_task_response", b_tr),
            ("band_coherence", b_co),
            ("band_lexical", b_lx),
            ("band_grammar", b_gr),
        ]:
            if val is None:
                null_fields[field] += 1

        # Criteria feedback
        cf = doc.get("criteria_feedback", {}) or {}
        if any(v for v in cf.values()):
            criteria_feedback_present += 1

    # Band 7+ cuts
    band_7_plus = sum(v for k, v in band_dist.items() if k >= 7.0)
    band_75_plus = sum(v for k, v in band_dist.items() if k >= 7.5)
    band_8_plus = sum(v for k, v in band_dist.items() if k >= 8.0)
    band_85_plus = sum(v for k, v in band_dist.items() if k >= 8.5)
    band_9 = band_dist.get(9.0, 0)

    # Word count stats
    word_counts.sort()
    n = len(word_counts)
    wc_stats = {}
    if n > 0:
        wc_stats = {
            "min": word_counts[0],
            "p25": word_counts[n // 4],
            "p50": word_counts[n // 2],
            "p75": word_counts[3 * n // 4],
            "p90": word_counts[int(n * 0.9)],
            "max": word_counts[-1],
            "avg": round(sum(word_counts) / n),
        }

    result = {
        "total_files": total,
        "parse_errors": len(errors),
        "band_distribution": dict(sorted(band_dist.items())),
        "band_7_plus": band_7_plus,
        "band_7_5_plus": band_75_plus,
        "band_8_plus": band_8_plus,
        "band_8_5_plus": band_85_plus,
        "band_9": band_9,
        "quality_tier": dict(quality_tier_dist),
        "task_type": dict(task_type_dist),
        "level": dict(level_dist),
        "criteria_complete_count": criteria_complete,
        "criteria_complete_pct": round(criteria_complete / total * 100, 1),
        "criteria_feedback_present": criteria_feedback_present,
        "criteria_feedback_pct": round(criteria_feedback_present / total * 100, 1),
        "word_count_stats": wc_stats,
        "null_fields": dict(null_fields.most_common()),
        "rag_eligibility": {
            "note": "RAG target: band >= 7.0 AND quality_tier=scored AND criteria_feedback present",
            "band_7_plus": band_7_plus,
            "scored_tier": quality_tier_dist.get("scored", 0),
        },
    }

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)

    # Print summary
    print("\n" + "=" * 60)
    print("=== ESSAYS_CLEAN AUDIT ===")
    print("=" * 60)
    print(f"Total files:       {total:,}")
    print(f"Parse errors:      {len(errors)}")
    print()
    print("--- Band Score Distribution ---")
    for band in sorted(band_dist.keys()):
        bar = "█" * (band_dist[band] // 200)
        print(f"  Band {band:.1f}: {band_dist[band]:>6,}  {bar}")
    print()
    print(f"Band 7.0+:  {band_7_plus:>6,}  ({band_7_plus/total*100:.1f}%)")
    print(f"Band 7.5+:  {band_75_plus:>6,}  ({band_75_plus/total*100:.1f}%)")
    print(f"Band 8.0+:  {band_8_plus:>6,}  ({band_8_plus/total*100:.1f}%)")
    print(f"Band 8.5+:  {band_85_plus:>6,}  ({band_85_plus/total*100:.1f}%)")
    print(f"Band 9.0:   {band_9:>6,}  ({band_9/total*100:.1f}%)")
    print()
    print("--- Quality & Task ---")
    for k, v in sorted(quality_tier_dist.items()):
        print(f"  quality_tier={k}: {v:,} ({v/total*100:.1f}%)")
    for k, v in sorted(task_type_dist.items()):
        print(f"  task_type={k}: {v:,} ({v/total*100:.1f}%)")
    print()
    print("--- Criteria ---")
    print(f"  All 4 criteria bands present: {criteria_complete:,} ({criteria_complete/total*100:.1f}%)")
    print(f"  Criteria feedback present:    {criteria_feedback_present:,} ({criteria_feedback_present/total*100:.1f}%)")
    print()
    print("--- Word Count ---")
    if wc_stats:
        print(f"  min={wc_stats['min']} | p25={wc_stats['p25']} | p50={wc_stats['p50']} | p75={wc_stats['p75']} | p90={wc_stats['p90']} | max={wc_stats['max']} | avg={wc_stats['avg']}")
    print()
    print(f"Output saved to: {OUTPUT_FILE}")

    # Phase 2 readiness assessment
    print()
    print("--- Phase 2 RAG Readiness for M1 Writing ---")
    rag_ready = quality_tier_dist.get("scored", 0)
    print(f"  essays_clean Band 7+:                 {band_7_plus:,}")
    print(f"  essays with quality_tier=scored:       {rag_ready:,}")
    if band_7_plus >= 5000:
        print("  ✅ SUFFICIENT for Qdrant embedding (target: 5,000+)")
    else:
        print(f"  ⚠️  BELOW TARGET — have {band_7_plus:,}, need 5,000+")

    return result


if __name__ == "__main__":
    audit_essays()
