#!/usr/bin/env python3
"""
audit_tests.py — Kiểm tra tests/valid/ và các thư mục liên quan
Làm rõ discrepancy: TIMELINE ghi 2,592 tests, thực tế 601
"""

import json
import random
from collections import Counter
from pathlib import Path

TESTS_VALID_DIR = Path(__file__).parents[2] / "tests" / "valid"
TESTS_JUNK_DIR = Path(__file__).parents[2] / "tests_junk"
TESTS_RECRAWL_DIR = Path(__file__).parents[2] / "tests_needs_recrawl"
OUTPUT_FILE = Path(__file__).parent / "output" / "tests_audit.json"

TIMELINE_EXPECTED = 2592

# All 19 question types
ALL_QUESTION_TYPES = {
    "TRUE_FALSE_NOT_GIVEN", "YES_NO_NOT_GIVEN",
    "MULTIPLE_CHOICE_SINGLE", "MULTIPLE_CHOICE_SINGLE_IMAGE",
    "CLASSIFICATION", "MULTIPLE_CHOICE_MULTIPLE",
    "SUMMARY_COMPLETION", "TABLE_COMPLETION", "NOTE_COMPLETION",
    "FORM_COMPLETION", "SENTENCE_COMPLETION", "SHORT_ANSWER",
    "DIAGRAM_LABEL", "MAP_LABEL", "MATCHING_HEADING",
    "MATCHING_INFORMATION", "MATCHING_FEATURES", "MATCHING_ENDINGS",
    "FLOW_CHART",
}


def scan_valid_tests():
    files = list(TESTS_VALID_DIR.glob("*.json"))
    total = len(files)
    print(f"Scanning {total} files in tests/valid/...")

    skill_dist = Counter()
    qtype_dist = Counter()
    category_dist = Counter()
    status_dist = Counter()
    has_audio = 0
    has_transcript = 0
    total_questions = 0
    total_sections = 0
    parse_errors = []

    for fp in files:
        try:
            with open(fp, encoding="utf-8") as f:
                doc = json.load(f)
        except Exception as e:
            parse_errors.append({"file": fp.name, "error": str(e)})
            continue

        exams = doc.get("exams", [])
        for exam in exams:
            category_dist[exam.get("category", "UNKNOWN")] += 1
            status_dist[exam.get("status", "UNKNOWN")] += 1

            sections = exam.get("sections", [])
            total_sections += len(sections)

            for section in sections:
                if section.get("audioUrl"):
                    has_audio += 1
                if section.get("transcriptMd"):
                    has_transcript += 1

                questions = section.get("questions", [])
                total_questions += len(questions)
                for q in questions:
                    skill = q.get("skill", "UNKNOWN")
                    qtype = q.get("type", "UNKNOWN")
                    skill_dist[skill] += 1
                    qtype_dist[qtype] += 1

    covered_types = set(qtype_dist.keys()) & ALL_QUESTION_TYPES
    missing_types = ALL_QUESTION_TYPES - covered_types

    return {
        "total_files": total,
        "parse_errors": len(parse_errors),
        "timeline_expected": TIMELINE_EXPECTED,
        "gap": TIMELINE_EXPECTED - total,
        "skill_distribution": dict(skill_dist),
        "question_type_distribution": dict(qtype_dist.most_common()),
        "covered_question_types": sorted(covered_types),
        "missing_question_types": sorted(missing_types),
        "category_distribution": dict(category_dist),
        "status_distribution": dict(status_dist),
        "total_sections": total_sections,
        "total_questions": total_questions,
        "avg_questions_per_file": round(total_questions / total, 1) if total else 0,
        "sections_with_audio": has_audio,
        "sections_with_transcript": has_transcript,
    }


def scan_junk_tests():
    files = list(TESTS_JUNK_DIR.glob("*.json")) if TESTS_JUNK_DIR.exists() else []
    total = len(files)
    if total == 0:
        return {"total_files": 0, "samples": []}

    # Sample 5 to understand why they're junk
    sample = random.sample(files, min(5, total))
    samples_info = []

    for fp in sample:
        try:
            with open(fp, encoding="utf-8") as f:
                doc = json.load(f)
            exams = doc.get("exams", [])
            sections = exams[0].get("sections", []) if exams else []
            questions = sections[0].get("questions", []) if sections else []
            samples_info.append({
                "file": fp.name,
                "exam_count": len(exams),
                "section_count": len(sections),
                "question_count": len(questions),
                "has_passage": bool(sections[0].get("passageMd")) if sections else False,
                "source_url": doc.get("source_reference_url", "")[:80],
            })
        except Exception as e:
            samples_info.append({"file": fp.name, "error": str(e)})

    return {"total_files": total, "samples": samples_info}


def scan_recrawl_tests():
    files = list(TESTS_RECRAWL_DIR.glob("*.json")) if TESTS_RECRAWL_DIR.exists() else []
    total = len(files)
    if total == 0:
        return {"total_files": 0, "recoverable": 0}

    # Sample to check if they have partial data
    sample = random.sample(files, min(5, total))
    partial_count = 0

    for fp in sample:
        try:
            with open(fp, encoding="utf-8") as f:
                doc = json.load(f)
            exams = doc.get("exams", [])
            sections = exams[0].get("sections", []) if exams else []
            # If has sections but missing questions, it's "partial"
            if sections and not sections[0].get("questions"):
                partial_count += 1
        except Exception:
            pass

    return {
        "total_files": total,
        "note": "These tests were flagged for recrawling — may have incomplete passages or missing questions",
        "partial_pct_from_sample": round(partial_count / min(5, total) * 100),
    }


def audit_tests():
    valid = scan_valid_tests()
    junk = scan_junk_tests()
    recrawl = scan_recrawl_tests()

    # Total available (all directories)
    total_all = valid["total_files"] + junk["total_files"] + recrawl["total_files"]

    output = {
        "valid": valid,
        "junk": junk,
        "recrawl": recrawl,
        "total_across_all_dirs": total_all,
        "explanation_of_discrepancy": (
            f"TIMELINE says {TIMELINE_EXPECTED:,} but valid={valid['total_files']:,}, "
            f"junk={junk['total_files']:,}, needs_recrawl={recrawl['total_files']:,}. "
            f"Total={total_all:,}. Gap={TIMELINE_EXPECTED - valid['total_files']:,} tests not yet validated."
        ),
    }

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print()
    print("=" * 60)
    print("=== TESTS AUDIT ===")
    print("=" * 60)
    print(f"tests/valid:          {valid['total_files']:>5,} files")
    print(f"tests_junk:           {junk['total_files']:>5,} files")
    print(f"tests_needs_recrawl:  {recrawl['total_files']:>5,} files")
    print(f"Total across all:     {total_all:>5,} files")
    print(f"TIMELINE expected:    {TIMELINE_EXPECTED:>5,} files")
    print(f"GAP (unvalidated):    {TIMELINE_EXPECTED - valid['total_files']:>5,} files")
    print()
    print("--- Skill Distribution (from questions) ---")
    for skill, cnt in sorted(valid["skill_distribution"].items()):
        print(f"  {skill}: {cnt:,}")
    print()
    print(f"Total questions: {valid['total_questions']:,} | Avg/file: {valid['avg_questions_per_file']}")
    print(f"Sections with audio: {valid['sections_with_audio']:,}")
    print(f"Sections with transcript: {valid['sections_with_transcript']:,}")
    print()
    print(f"Question types covered: {len(valid['covered_question_types'])}/19")
    if valid["missing_question_types"]:
        print(f"Missing types: {', '.join(valid['missing_question_types'])}")
    print()
    print(f"Output saved to: {OUTPUT_FILE}")

    return output


if __name__ == "__main__":
    audit_tests()
