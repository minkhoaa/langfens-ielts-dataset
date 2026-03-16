#!/usr/bin/env python3
"""
audit_hf_datasets.py — Scan tất cả 43 HF dataset folders
Phân loại: skill, band score presence, usability cho M1/M2/M3
"""

import json
import os
from collections import Counter
from pathlib import Path

HF_DIR = Path(__file__).parents[2] / "hf_datasets"
OUTPUT_FILE = Path(__file__).parent / "output" / "hf_datasets_audit.json"

# Keywords để detect skill và usability
SPEAKING_KEYWORDS = {"speaking", "speech", "roleplay", "conversation", "cue", "part2", "ielts-speaking"}
GRAMMAR_KEYWORDS = {"grammar", "error", "correction", "mistake", "incorrect", "fix"}
WRITING_KEYWORDS = {"writing", "essay", "task1", "task2", "ielts_writing"}

# Known Phase 2 missing datasets
EXPECTED_MISSING = {
    "JackRong__IELTS-writing-feedback-reasoning",
    "vietnanh0802__ielts_writing_training_data_prepared",
}


def detect_skill_from_name(folder_name: str) -> str:
    lower = folder_name.lower()
    if any(k in lower for k in SPEAKING_KEYWORDS):
        return "speaking"
    if any(k in lower for k in GRAMMAR_KEYWORDS):
        return "grammar"
    if any(k in lower for k in WRITING_KEYWORDS):
        return "writing"
    return "unknown"


def detect_usability(folder_name: str, skill: str, has_band: bool, raw_fields: list) -> list:
    uses = []
    lower = folder_name.lower()
    raw_lower = " ".join(raw_fields).lower()

    if skill in ("writing", "unknown") and has_band:
        uses.append("M1_writing_finetune")
    if skill == "writing" and any(k in raw_lower for k in ["feedback", "chosen", "rejected", "scoring"]):
        uses.append("M1_writing_finetune")
    if skill == "speaking":
        uses.append("M2_speaking_finetune")
    if any(k in raw_lower for k in GRAMMAR_KEYWORDS) or any(k in lower for k in GRAMMAR_KEYWORDS):
        uses.append("M3_grammar_finetune")
    if "dpo" in lower or "preference" in lower:
        uses.append("M1_writing_finetune")  # DPO pairs useful for writing
    if "instruction" in lower or "tuning" in lower:
        uses.append("M1_writing_finetune")

    return list(set(uses)) if uses else ["none"]


def scan_folder(folder_path: Path) -> dict:
    files = list(folder_path.glob("*.json"))
    total = len(files)
    if total == 0:
        return {
            "folder": folder_path.name,
            "file_count": 0,
            "skill": detect_skill_from_name(folder_path.name),
            "has_band_score_pct": 0,
            "avg_word_count": None,
            "raw_fields": [],
            "usability": ["none"],
            "sample_prompt": None,
            "note": "EMPTY",
        }

    # Sample up to 10 files for analysis
    sample_size = min(10, total)
    sample_files = files[:sample_size]

    band_count = 0
    word_counts = []
    all_raw_fields = set()
    sample_prompt = None

    for fp in sample_files:
        try:
            with open(fp, encoding="utf-8") as f:
                doc = json.load(f)
        except Exception:
            continue

        content = doc.get("content", {}) or {}
        band = content.get("bandScore")
        if band is not None:
            band_count += 1

        wc = content.get("wordCount")
        if wc:
            word_counts.append(int(wc))

        raw = doc.get("metadata", {}).get("rawFields", {}) or {}
        all_raw_fields.update(raw.keys())

        if sample_prompt is None:
            prompt = content.get("prompt", "")
            if prompt:
                sample_prompt = prompt[:120] + "..." if len(prompt) > 120 else prompt

    has_band_pct = round(band_count / sample_size * 100) if sample_size > 0 else 0
    avg_wc = round(sum(word_counts) / len(word_counts)) if word_counts else None
    raw_fields_list = sorted(all_raw_fields)

    skill = detect_skill_from_name(folder_path.name)
    usability = detect_usability(folder_path.name, skill, has_band_pct > 0, raw_fields_list)

    return {
        "folder": folder_path.name,
        "file_count": total,
        "skill": skill,
        "has_band_score_pct": has_band_pct,
        "avg_word_count": avg_wc,
        "raw_fields": raw_fields_list,
        "usability": usability,
        "sample_prompt": sample_prompt,
        "note": "",
    }


def audit_hf_datasets():
    folders = sorted([d for d in HF_DIR.iterdir() if d.is_dir()])
    print(f"Found {len(folders)} dataset folders in {HF_DIR}")

    results = []
    total_files = 0
    missing_expected = []

    for folder in folders:
        info = scan_folder(folder)
        results.append(info)
        total_files += info["file_count"]
        print(f"  {folder.name[:55]:<55} | {info['file_count']:>6} files | skill={info['skill']:<10} | band={info['has_band_score_pct']:>3}% | uses={','.join(info['usability'])}")

    # Check for expected missing
    existing_names = {r["folder"] for r in results}
    for name in EXPECTED_MISSING:
        if name not in existing_names:
            missing_expected.append(name)

    # Categorize by usability
    m1_datasets = [r for r in results if "M1_writing_finetune" in r["usability"]]
    m2_datasets = [r for r in results if "M2_speaking_finetune" in r["usability"]]
    m3_datasets = [r for r in results if "M3_grammar_finetune" in r["usability"]]
    none_datasets = [r for r in results if r["usability"] == ["none"]]

    output = {
        "total_folders": len(folders),
        "total_files": total_files,
        "missing_expected_datasets": missing_expected,
        "datasets": results,
        "summary": {
            "M1_writing_usable": {
                "count": len(m1_datasets),
                "total_files": sum(r["file_count"] for r in m1_datasets),
                "datasets": [r["folder"] for r in m1_datasets],
            },
            "M2_speaking_usable": {
                "count": len(m2_datasets),
                "total_files": sum(r["file_count"] for r in m2_datasets),
                "datasets": [r["folder"] for r in m2_datasets],
            },
            "M3_grammar_usable": {
                "count": len(m3_datasets),
                "total_files": sum(r["file_count"] for r in m3_datasets),
                "datasets": [r["folder"] for r in m3_datasets],
            },
            "not_usable": len(none_datasets),
        },
    }

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print()
    print("=" * 60)
    print("=== HF DATASETS AUDIT ===")
    print("=" * 60)
    print(f"Total folders: {len(folders)} | Total files: {total_files:,}")
    print()

    if missing_expected:
        print("⚠️  MISSING EXPECTED DATASETS:")
        for m in missing_expected:
            print(f"   ❌ {m}")
        print()

    s = output["summary"]
    print(f"M1 Writing usable:  {s['M1_writing_usable']['count']} datasets | {s['M1_writing_usable']['total_files']:,} files")
    for d in s["M1_writing_usable"]["datasets"]:
        print(f"   ✅ {d}")
    print()
    print(f"M2 Speaking usable: {s['M2_speaking_usable']['count']} datasets | {s['M2_speaking_usable']['total_files']:,} files")
    for d in s["M2_speaking_usable"]["datasets"]:
        print(f"   ✅ {d}")
    print()
    print(f"M3 Grammar usable:  {s['M3_grammar_usable']['count']} datasets | {s['M3_grammar_usable']['total_files']:,} files")
    for d in s["M3_grammar_usable"]["datasets"]:
        print(f"   ✅ {d}")
    print()
    print(f"Not usable: {s['not_usable']} datasets")
    print()
    print(f"Output saved to: {OUTPUT_FILE}")

    return output


if __name__ == "__main__":
    audit_hf_datasets()
