#!/usr/bin/env python3
"""
LANGFENS Import Schema Validator
Validates exam JSON files against the strict contract before pipeline processing.
Usage:
    python3 validate_import.py <file.json>
    python3 validate_import.py --batch /path/to/dir/
    python3 validate_import.py --fix <file.json>   # auto-fix common issues
"""
import json
import sys
import re
import uuid
import hashlib
import argparse
from pathlib import Path
from datetime import datetime, timezone
from typing import Any

# ──────────────────────────────────────────────
# Paths
# ──────────────────────────────────────────────
DATASET_DIR     = Path(__file__).parent
SCHEMA_DIR      = DATASET_DIR / "schema"
FAILED_DIR      = DATASET_DIR.parent / "failed_validation"
VALIDATED_DIR   = DATASET_DIR.parent / "validated"
BE_SCHEMA_PATH  = Path.home() / "Projects/Project_Langfens_Microservice/scripts/crawler/exam-import.schema.json"
FAILED_DIR.mkdir(exist_ok=True)
VALIDATED_DIR.mkdir(exist_ok=True)

# ──────────────────────────────────────────────
# Constants from schema + FE analysis
# ──────────────────────────────────────────────
VALID_TYPES = {
    "MULTIPLE_CHOICE_SINGLE", "MULTIPLE_CHOICE_MULTIPLE", "TRUE_FALSE_NOT_GIVEN",
    "YES_NO_NOT_GIVEN", "MULTIPLE_CHOICE_SINGLE_IMAGE", "SUMMARY_COMPLETION",
    "TABLE_COMPLETION", "NOTE_COMPLETION", "FORM_COMPLETION", "SENTENCE_COMPLETION",
    "SHORT_ANSWER", "DIAGRAM_LABEL", "MAP_LABEL", "MATCHING_HEADING",
    "MATCHING_INFORMATION", "MATCHING_FEATURES", "MATCHING_ENDINGS",
    "CLASSIFICATION", "FLOW_CHART",
}
VALID_SKILLS     = {"READING", "LISTENING", "WRITING", "SPEAKING"}
VALID_CATEGORIES = {"IELTS", "TOEIC", "VSTEP", "PLACEMENT"}
VALID_LEVELS     = {"A1", "A2", "B1", "B2", "C1", "C2"}
VALID_STATUSES   = {"DRAFT", "PUBLISHED", "ARCHIVED"}
SLUG_RE          = re.compile(r'^[a-z0-9]+(?:-[a-z0-9]+)*$')
UUID_RE          = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$', re.I)
BLANK_RE         = re.compile(r'_{3,}')
LEADING_NUM_RE   = re.compile(r'^\s*\d+[\.\)]\s+')
FLOW_SLUG_RE     = re.compile(r'^[a-z0-9]+(?:-[a-z0-9]+)*$')
ROMAN_DOT_RE     = re.compile(r'^[ivxlc]+\.\s+', re.I)

COMPLETION_TYPES = {
    "SUMMARY_COMPLETION", "TABLE_COMPLETION", "NOTE_COMPLETION",
    "FORM_COMPLETION", "SENTENCE_COMPLETION", "DIAGRAM_LABEL", "MAP_LABEL",
}
CHOICE_TYPES = {
    "TRUE_FALSE_NOT_GIVEN", "YES_NO_NOT_GIVEN", "MULTIPLE_CHOICE_SINGLE",
    "MULTIPLE_CHOICE_MULTIPLE", "MULTIPLE_CHOICE_SINGLE_IMAGE", "CLASSIFICATION",
    "MATCHING_HEADING",
}
LETTER_MATCH_TYPES = {"MATCHING_FEATURES", "MATCHING_ENDINGS", "MATCHING_INFORMATION"}


class ValidationResult:
    def __init__(self):
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, msg: str): self.errors.append(msg)
    def warn(self, msg: str): self.warnings.append(msg)

    @property
    def passed(self) -> bool: return len(self.errors) == 0

    def summary(self) -> str:
        lines = []
        if self.errors:
            lines.append(f"  ✗ {len(self.errors)} ERROR(s):")
            for e in self.errors[:20]: lines.append(f"    - {e}")
            if len(self.errors) > 20: lines.append(f"    ... and {len(self.errors)-20} more")
        if self.warnings:
            lines.append(f"  ⚠ {len(self.warnings)} WARNING(s):")
            for w in self.warnings[:10]: lines.append(f"    - {w}")
        return "\n".join(lines)


def is_uuid(s: Any) -> bool:
    if not isinstance(s, str): return False
    return bool(UUID_RE.match(s))

def is_slug(s: Any) -> bool:
    if not isinstance(s, str): return False
    return bool(SLUG_RE.match(s)) and 3 <= len(s) <= 128


def validate_option(opt: Any, qidx: int, oidx: int, result: ValidationResult):
    path = f"Q{qidx}.options[{oidx}]"
    if not isinstance(opt, dict):
        result.error(f"{path}: must be object"); return
    if not is_uuid(opt.get("id")):
        result.error(f"{path}.id: must be UUID (CRITICAL — FE uses this as answer value, got: {opt.get('id')!r})")
    if not isinstance(opt.get("idx"), int) or opt.get("idx", 0) < 1:
        result.error(f"{path}.idx: must be integer ≥ 1")
    if not isinstance(opt.get("contentMd"), str) or not opt.get("contentMd", "").strip():
        result.error(f"{path}.contentMd: must be non-empty string")
    if not isinstance(opt.get("isCorrect"), bool):
        result.error(f"{path}.isCorrect: must be boolean")


def validate_question(q: Any, section_idx: int, qidx_pos: int, result: ValidationResult):
    if not isinstance(q, dict):
        result.error(f"S{section_idx}.questions[{qidx_pos}]: must be object"); return

    path = f"Q{q.get('idx','?')}"

    # Required field types
    if not is_uuid(q.get("id")):
        result.error(f"{path}.id: must be UUID")
    idx = q.get("idx")
    if not isinstance(idx, int) or not (1 <= idx <= 50):
        result.error(f"{path}.idx: must be integer 1–50 (got {idx!r})")

    qtype = q.get("type")
    if qtype not in VALID_TYPES:
        result.error(f"{path}.type: invalid '{qtype}' — must be one of {sorted(VALID_TYPES)}")
        return  # can't continue type-specific checks

    if q.get("skill") not in VALID_SKILLS:
        result.error(f"{path}.skill: must be one of {VALID_SKILLS}")
    if not isinstance(q.get("difficulty"), int) or q.get("difficulty", 0) < 1:
        result.error(f"{path}.difficulty: must be integer ≥ 1")

    prompt = q.get("promptMd", "")
    if not isinstance(prompt, str) or not prompt.strip():
        result.error(f"{path}.promptMd: must be non-empty string")
    elif LEADING_NUM_RE.match(prompt):
        result.error(f"{path}.promptMd: must NOT have leading number (FE auto-renders idx) — found: {prompt[:30]!r}")

    # Answer fields — none can be missing
    for field, expected_type, empty_val in [
        ("options",               list, []),
        ("blankAcceptTexts",      dict, {}),
        ("blankAcceptRegex",      dict, {}),
        ("matchPairs",            dict, {}),
        ("orderCorrects",         list, []),
        ("shortAnswerAcceptTexts",list, []),
        ("shortAnswerAcceptRegex",list, []),
    ]:
        val = q.get(field)
        if val is None:
            result.error(f"{path}.{field}: must not be null (use {type(empty_val).__name__} empty)")
        elif not isinstance(val, (expected_type, type(None))):
            result.error(f"{path}.{field}: expected {expected_type.__name__}")

    options         = q.get("options") or []
    blank_texts     = q.get("blankAcceptTexts") or {}
    match_pairs     = q.get("matchPairs") or {}
    order_corrects  = q.get("orderCorrects") or []
    short_texts     = q.get("shortAnswerAcceptTexts") or []

    # ── Type-specific validation ─────────────────────────────────────────────

    if qtype == "TRUE_FALSE_NOT_GIVEN":
        if len(options) != 3:
            result.error(f"{path}: TFNG must have exactly 3 options, got {len(options)}")
        else:
            expected = ["TRUE", "FALSE", "NOT GIVEN"]
            for i, (opt, exp) in enumerate(zip(options, expected)):
                if opt.get("contentMd") != exp:
                    result.error(f"{path}.options[{i}].contentMd: must be exactly '{exp}' (case-sensitive)")

    elif qtype == "YES_NO_NOT_GIVEN":
        if len(options) != 3:
            result.error(f"{path}: YNNG must have exactly 3 options, got {len(options)}")
        else:
            expected = ["YES", "NO", "NOT GIVEN"]
            for i, (opt, exp) in enumerate(zip(options, expected)):
                if opt.get("contentMd") != exp:
                    result.error(f"{path}.options[{i}].contentMd: must be exactly '{exp}' (case-sensitive)")

    elif qtype in {"MULTIPLE_CHOICE_SINGLE", "MULTIPLE_CHOICE_SINGLE_IMAGE"}:
        if len(options) < 2:
            result.error(f"{path}: MCQ_SINGLE needs ≥ 2 options, got {len(options)}")
        correct = sum(1 for o in options if o.get("isCorrect"))
        if correct != 1:
            result.error(f"{path}: MCQ_SINGLE must have exactly 1 isCorrect=true, got {correct}")

    elif qtype == "MULTIPLE_CHOICE_MULTIPLE":
        if len(options) < 3:
            result.error(f"{path}: MCQ_MULTIPLE needs ≥ 3 options, got {len(options)}")
        correct = sum(1 for o in options if o.get("isCorrect"))
        if correct < 2:
            result.error(f"{path}: MCQ_MULTIPLE must have ≥ 2 isCorrect=true, got {correct}")

    elif qtype == "MATCHING_HEADING":
        if len(options) < 5:
            result.error(f"{path}: MATCHING_HEADING needs ≥ 5 heading options, got {len(options)}")
        for i, opt in enumerate(options):
            cmd = opt.get("contentMd", "")
            if not ROMAN_DOT_RE.match(cmd):
                result.error(f"{path}.options[{i}].contentMd: must start with roman numeral + dot, e.g. 'vi. Title' (got {cmd[:30]!r})")
        if not match_pairs:
            result.error(f"{path}.matchPairs: MATCHING_HEADING must have matchPairs with 'section-{{letter}}' key")
        else:
            for k in match_pairs:
                if not k.startswith("section-"):
                    result.error(f"{path}.matchPairs key '{k}': must be 'section-{{letter}}'")

    elif qtype in {"MATCHING_INFORMATION", "MATCHING_FEATURES", "MATCHING_ENDINGS"}:
        if options:
            result.error(f"{path}.options: must be [] for {qtype}")
        if not match_pairs:
            result.error(f"{path}.matchPairs: must be non-empty for {qtype}")
        else:
            prefix_map = {
                "MATCHING_INFORMATION": "info-q",
                "MATCHING_FEATURES":    "feature-q",
                "MATCHING_ENDINGS":     "ending-q",
            }
            prefix = prefix_map[qtype]
            for k, v in match_pairs.items():
                if not k.startswith(prefix):
                    result.warn(f"{path}.matchPairs key '{k}': expected prefix '{prefix}'")
                # Check letter values are A-J
                letters = v if isinstance(v, list) else []
                for item in letters:
                    if isinstance(item, str) and len(item) == 1 and item.upper() != item:
                        result.error(f"{path}.matchPairs['{k}']: answer letter must be UPPERCASE, got '{item}'")
                    if isinstance(item, str) and len(item) == 1 and item.upper() not in "ABCDEFGHIJ":
                        result.error(f"{path}.matchPairs['{k}']: answer '{item}' out of A–J range")

    elif qtype == "CLASSIFICATION":
        if not options:
            result.error(f"{path}.options: CLASSIFICATION must have category options")
        if not match_pairs:
            result.error(f"{path}.matchPairs: CLASSIFICATION must have matchPairs with 'class-q{{idx}}' key")
        correct = sum(1 for o in options if o.get("isCorrect"))
        if correct != 1:
            result.error(f"{path}: CLASSIFICATION must have exactly 1 isCorrect=true option, got {correct}")

    elif qtype in COMPLETION_TYPES:
        if options:
            result.error(f"{path}.options: must be [] for {qtype}")
        blanks_in_prompt = len(BLANK_RE.findall(prompt))
        if blanks_in_prompt == 0:
            result.error(f"{path}.promptMd: {qtype} must have at least one _______ blank marker")
        if blank_texts:
            if blanks_in_prompt != len(blank_texts):
                result.error(f"{path}: blank count in promptMd ({blanks_in_prompt}) ≠ blankAcceptTexts keys ({len(blank_texts)})")
            # Check 0-indexed keys
            for k in blank_texts:
                if qtype in {"DIAGRAM_LABEL", "MAP_LABEL"}:
                    if not k.isdigit():
                        result.error(f"{path}.blankAcceptTexts key '{k}': DIAGRAM/MAP_LABEL keys must be question idx numbers")
                else:
                    if not k.isdigit() or int(k) >= blanks_in_prompt:
                        result.error(f"{path}.blankAcceptTexts key '{k}': must be 0-indexed string (0, 1, 2...), got '{k}'")
        else:
            result.warn(f"{path}.blankAcceptTexts: empty — no answer keys defined for {qtype}")

    elif qtype == "SHORT_ANSWER":
        if options:
            result.error(f"{path}.options: must be [] for SHORT_ANSWER")
        if not short_texts:
            result.error(f"{path}.shortAnswerAcceptTexts: must be non-empty for SHORT_ANSWER")

    elif qtype == "FLOW_CHART":
        if options:
            result.error(f"{path}.options: must be [] for FLOW_CHART")
        if not order_corrects:
            result.error(f"{path}.orderCorrects: must be non-empty for FLOW_CHART")
        else:
            for i, slug in enumerate(order_corrects):
                if not isinstance(slug, str) or not FLOW_SLUG_RE.match(slug):
                    result.error(f"{path}.orderCorrects[{i}]: must be slug format (lowercase-hyphen), got '{slug}'")

    # Validate individual options
    if isinstance(options, list):
        for i, opt in enumerate(options):
            validate_option(opt, q.get("idx", "?"), i, result)


def validate_section(sec: Any, exam_id: str, sec_pos: int, result: ValidationResult):
    if not isinstance(sec, dict):
        result.error(f"sections[{sec_pos}]: must be object"); return

    path = f"sections[{sec_pos}]"
    if not is_uuid(sec.get("id")):
        result.error(f"{path}.id: must be UUID")
    idx = sec.get("idx")
    if not isinstance(idx, int) or idx < 1:
        result.error(f"{path}.idx: must be integer ≥ 1")
    if not isinstance(sec.get("title"), str) or not sec.get("title", "").strip():
        result.error(f"{path}.title: must be non-empty string")

    questions = sec.get("questions")
    if not isinstance(questions, list) or len(questions) == 0:
        result.error(f"{path}.questions: must be non-empty array"); return

    # Check passage for reading sections
    skill_set = {q.get("skill") for q in questions if isinstance(q, dict)}
    if "READING" in skill_set:
        passage = sec.get("passageMd", "") or ""
        word_count = len(passage.split())
        if word_count < 100:
            result.warn(f"{path}.passageMd: Reading section has very short passage ({word_count} words, recommend ≥ 500)")
        if passage and not re.search(r'\*\*Paragraph [A-L]\.\*\*', passage):
            result.warn(f"{path}.passageMd: No **Paragraph X.** labels found — check paragraph formatting")
    if "LISTENING" in skill_set and not sec.get("audioUrl"):
        result.warn(f"{path}.audioUrl: Listening section missing audioUrl")

    # Check idx sequence
    indices = [q.get("idx") for q in questions if isinstance(q, dict) and isinstance(q.get("idx"), int)]
    indices.sort()
    for i in range(len(indices) - 1):
        gap = indices[i+1] - indices[i]
        if gap > 5:
            result.error(f"{path}: question idx gap too large ({indices[i]} → {indices[i+1]}, gap={gap}, max=5)")

    for i, q in enumerate(questions):
        validate_question(q, idx or sec_pos+1, i, result)


def validate_exam(exam: Any, result: ValidationResult):
    if not isinstance(exam, dict):
        result.error("exam: must be object"); return

    if not is_uuid(exam.get("id")):
        result.error("exam.id: must be UUID")
    if not is_slug(exam.get("slug")):
        result.error(f"exam.slug: must match ^[a-z0-9]+(?:-[a-z0-9]+)*$ (3-128 chars), got {exam.get('slug')!r}")
    if not isinstance(exam.get("title"), str) or not exam.get("title", "").strip():
        result.error("exam.title: must be non-empty string")
    if exam.get("category") not in VALID_CATEGORIES:
        result.error(f"exam.category: must be one of {VALID_CATEGORIES}, got {exam.get('category')!r}")
    if exam.get("level") not in VALID_LEVELS:
        result.error(f"exam.level: must be one of {VALID_LEVELS}, got {exam.get('level')!r}")
    if not isinstance(exam.get("durationMin"), int) or exam.get("durationMin", 0) < 1:
        result.error("exam.durationMin: must be integer ≥ 1")
    status = exam.get("status", "DRAFT")
    if status not in VALID_STATUSES:
        result.error(f"exam.status: must be one of {VALID_STATUSES}")
    if status == "PUBLISHED":
        result.warn("exam.status = PUBLISHED — only set this after human review!")

    sections = exam.get("sections")
    if not isinstance(sections, list) or len(sections) == 0:
        result.error("exam.sections: must be non-empty array"); return

    for i, sec in enumerate(sections):
        validate_section(sec, exam.get("id", ""), i, result)


def validate_file(path: Path, source_url: str = "") -> ValidationResult:
    result = ValidationResult()

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        result.error(f"JSON parse error: {e}")
        return result

    if not isinstance(data, dict):
        result.error("Root must be object"); return result

    sv = data.get("schemaVersion")
    if not isinstance(sv, str) or not re.match(r'^\d+\.\d+\.\d+$', sv):
        result.error(f"schemaVersion must be semver string e.g. '1.0.0', got {sv!r}")

    exams = data.get("exams")
    if not isinstance(exams, list) or len(exams) == 0:
        result.error("exams must be non-empty array"); return result

    for exam in exams:
        validate_exam(exam, result)

    return result


def write_failed(source_path: Path, source_url: str, result: ValidationResult):
    content = source_path.read_text(encoding="utf-8")
    md5 = hashlib.md5(source_url.encode() if source_url else content.encode()).hexdigest()
    out = {
        "source_url": source_url or str(source_path),
        "source_file": str(source_path),
        "scraped_at": datetime.now(timezone.utc).isoformat(),
        "validation_errors": result.errors,
        "validation_warnings": result.warnings,
    }
    try:
        out["raw_data"] = json.loads(content)
    except Exception:
        out["raw_data"] = content

    dest = FAILED_DIR / f"{md5}.json"
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    return dest


def main():
    parser = argparse.ArgumentParser(description="Langfens import schema validator")
    parser.add_argument("file", nargs="?", help="JSON file to validate")
    parser.add_argument("--batch", metavar="DIR", help="Validate all *.json files in directory")
    parser.add_argument("--url", default="", help="Source URL for dead-letter file naming")
    args = parser.parse_args()

    if args.batch:
        batch_dir = Path(args.batch)
        files = list(batch_dir.glob("*.json"))
        print(f"Validating {len(files)} files in {batch_dir}")
        passed = failed = 0
        for f in files:
            r = validate_file(f)
            if r.passed:
                passed += 1
                print(f"  ✓ {f.name}")
            else:
                failed += 1
                dest = write_failed(f, args.url or f.stem, r)
                print(f"  ✗ {f.name} → {dest.name}")
                print(r.summary())
        print(f"\nResults: {passed} passed, {failed} failed")
        sys.exit(0 if failed == 0 else 1)

    elif args.file:
        path = Path(args.file)
        if not path.exists():
            print(f"File not found: {path}"); sys.exit(1)
        r = validate_file(path, args.url)
        print(f"\n{'✓ PASSED' if r.passed else '✗ FAILED'}: {path.name}")
        print(r.summary())
        if not r.passed:
            dest = write_failed(path, args.url or path.stem, r)
            print(f"\nDead-letter written to: {dest}")
        sys.exit(0 if r.passed else 1)

    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
