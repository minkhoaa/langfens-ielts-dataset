#!/usr/bin/env python3
"""
Cleanup Pass A: Surgical fix + purge for IELTS dataset.

Usage:
    python scripts/cleanup_pass_a.py --dry-run          # preview (default)
    python scripts/cleanup_pass_a.py --execute          # apply all stages
    python scripts/cleanup_pass_a.py --stage 1 --execute  # single stage

Stages:
    1  Jackrong field swap (essay in topic, LLM eval in essay_text)
    2  lijinyang removal (irrecoverable — no student essay in source)
    3  hadeelbkh essay extraction
    4  Criteria feedback cleanup (strip band numbers, remove copy-paste)
    5  Band score validation (flag inconsistencies)
    6  Test domain purge (non-IELTS sites)
    7  Test question/passage fix (placeholder answers, broken TFNG, passage artifacts)
"""
import argparse, json, re, shutil, sys
from datetime import datetime, timezone
from pathlib import Path
from collections import defaultdict

ROOT = Path(__file__).parent.parent
ESSAYS_DIR = ROOT / "essays_clean"
ESSAYS_NO_SOURCE_DIR = ROOT / "essays_no_source"
TESTS_VALID_DIR = ROOT / "tests" / "valid"
TESTS_JUNK_DIR = ROOT / "tests_junk"
REPORT_PATH = ROOT / "cleanup_pass_a_report.json"

try:
    from tqdm import tqdm
except ImportError:
    def tqdm(it, **kw): return it


def normalize_text(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r'\s+', ' ', text)
    return text[:300]


def level_from_band(band):
    if band is None: return 'B2'
    if band >= 8.0: return 'C2'
    if band >= 7.0: return 'C1'
    if band >= 5.5: return 'B2'
    if band >= 4.0: return 'B1'
    if band >= 3.0: return 'A2'
    return 'A1'


# ── Stage 1: Jackrong ─────────────────────────────

def is_jackrong(essay: dict) -> bool:
    return "Jackrong" in essay.get("source_url", "")


def fix_jackrong_fields(essay: dict) -> dict:
    """Split topic into IELTS question + student essay. Returns modified copy."""
    topic = essay.get("topic", "")
    essay_text = essay.get("essay_text", "")

    if "\n\n" not in topic:
        essay["_skipped_reason"] = "no_separator"
        return essay

    parts = topic.split("\n\n", 1)
    ielts_question = parts[0].strip()
    student_essay = parts[1].strip()

    if len(student_essay.split()) < 30:
        essay["_skipped_reason"] = "essay_too_short"
        return essay

    essay["_original_essay_text"] = essay_text
    essay["_original_topic"] = topic
    essay["topic"] = ielts_question
    essay["essay_text"] = student_essay
    essay["word_count"] = len(student_essay.split())
    essay.pop("_skipped_reason", None)
    return essay


# ── Stage 2: lijinyang ────────────────────────────

_LIJINYANG_EVAL_PAT = re.compile(
    r'^(\*{0,2}#{0,2}\s*)?(Task Achievement|Task Response|Coherence and Cohesion|Lexical Resource|Grammatical)',
    re.I
)

def is_lijinyang_unrecoverable(essay: dict) -> bool:
    if "lijinyang" not in essay.get("source_url", ""):
        return False
    essay_text = essay.get("essay_text", "")
    return bool(_LIJINYANG_EVAL_PAT.match(essay_text.lstrip()))


# ── Stage 3: hadeelbkh ───────────────────────────

_HADEEL_START_PAT = re.compile(
    r'^(You are an expert IELTS examiner|\[INST\])',
    re.I
)
_HADEEL_PROMPT_PAT = re.compile(r'\*{0,2}Prompt:\*{0,2}\s*\n(.*?)\n\n', re.S | re.I)
_HADEEL_ESSAY_PAT  = re.compile(r'\*{0,2}Essay:\*{0,2}\s*\n(.*?)\n\n(?:\*{0,2}Task Response|\*{0,2}Coherence)', re.S | re.I)


def is_hadeelbkh_contaminated(essay: dict) -> bool:
    return bool(_HADEEL_START_PAT.match(essay.get("essay_text", "").lstrip()))


def extract_hadeelbkh_fields(essay: dict) -> dict:
    text = essay.get("essay_text", "")
    prompt_m = _HADEEL_PROMPT_PAT.search(text)
    essay_m  = _HADEEL_ESSAY_PAT.search(text)

    if not prompt_m or not essay_m:
        essay["_skipped_reason"] = "markers_not_found"
        return essay

    essay["_original_essay_text"] = text
    essay["_original_topic"] = essay.get("topic", "")
    essay["topic"] = prompt_m.group(1).strip()
    essay["essay_text"] = essay_m.group(1).strip()
    essay["word_count"] = len(essay["essay_text"].split())
    essay.pop("_skipped_reason", None)
    return essay


# ── Stage 4: Feedback cleanup ─────────────────────

_FB_PREFIX_PAT = re.compile(r'^\d+\.?\d*\s+')
_FB_SCORE_PAT  = re.compile(
    r'^[\*\-\s]*Suggested Band Score(?:\s*\([^)]*\))?\s*[:：]\s*\d+\.?\d*\s*$',
    re.I | re.M
)


def strip_feedback_band_prefix(text: str) -> str:
    return _FB_PREFIX_PAT.sub('', text.strip())


def strip_feedback_score_lines(text: str) -> str:
    lines = text.splitlines()
    cleaned = [l for l in lines if not _FB_SCORE_PAT.match(l.strip())]
    return '\n'.join(cleaned).strip()


def detect_copy_paste_feedback(feedback: dict) -> bool:
    """True if ≥2 criteria feedbacks share >85% character overlap."""
    if not feedback:
        return False
    values = [v for v in feedback.values() if v and len(v) > 50]
    if len(values) < 2:
        return False
    for i in range(len(values)):
        for j in range(i + 1, len(values)):
            a, b = values[i], values[j]
            shorter = min(len(a), len(b))
            common = sum(ca == cb for ca, cb in zip(a, b))
            overlap = common / shorter if shorter else 0
            if overlap > 0.85:
                return True
    return False


# ── Stage 5: Band validation ──────────────────────

def check_band_inconsistency(essay: dict) -> dict:
    overall = essay.get("band_overall")
    criteria = [
        essay.get("band_task_response"),
        essay.get("band_coherence"),
        essay.get("band_lexical"),
        essay.get("band_grammar"),
    ]
    if overall is None or any(c is None for c in criteria):
        return essay

    mean_criteria = sum(criteria) / len(criteria)
    if abs(overall - mean_criteria) > 1.5:
        essay["_band_inconsistency"] = True
        if essay.get("quality_tier") == "complete":
            essay["quality_tier"] = "scored"
    else:
        essay.pop("_band_inconsistency", None)
    return essay


# ── Stage 6: Test domain purge ────────────────────

def has_non_ascii_passage(data: dict, threshold: float = 0.10) -> bool:
    """True if any section's passageMd has >threshold non-ASCII characters."""
    for exam in data.get("exams", []):
        for section in exam.get("sections", []):
            passage = section.get("passageMd", "")
            if not passage:
                continue
            non_ascii = sum(1 for c in passage if ord(c) > 127)
            if len(passage) > 0 and (non_ascii / len(passage)) > threshold:
                return True
    return False


_JUNK_DOMAINS = {
    "pw.live",
    "ottawa-english.com",
    "tuhocielts.vn",
    "uspeak.io",
    "admissify.com",
    "tienganhedu.com",
    "langogh.com",
    "edvoy.com",
    "prepedu.com",
    "cambridgeenglish.org",
}


def is_junk_domain(url: str) -> bool:
    from urllib.parse import urlparse
    try:
        host = urlparse(url).netloc.lower()
        if host.startswith("www."):
            host = host[4:]
        return any(host == d or host.endswith("." + d) for d in _JUNK_DOMAINS)
    except Exception:
        return False


# ── Stage 7: Test question/passage fix ───────────

_INSTRUCTION_PATS = [
    re.compile(r'^Choose NO MORE THAN', re.I),
    re.compile(r'^Write your answers in box', re.I),
    re.compile(r'^Questions?\s+\d', re.I),
    re.compile(r'^Answer the (following )?questions', re.I),
    re.compile(r'^Need an explanation', re.I),
    re.compile(r"^Visit '", re.I),
    re.compile(r'^(Name|Email|Subject|Message|Submit)\s*$', re.I),
]
_ANSWER_KEY_PAT = re.compile(r'^\d{1,2}\.\s+\w')  # "15. family" — trailing only

_QUESTION_KEYWORDS = re.compile(
    r'(\?|_{3,}|Complete|Choose|Write|Fill|Name|List|Identify|Which|What|How|When|Where|Who)',
    re.I
)


def clean_passage_md(passage: str) -> str:
    lines = passage.splitlines()
    # Find where trailing answer-key block starts (work backwards from end)
    trailing_start = len(lines)
    for i in range(len(lines) - 1, -1, -1):
        if _ANSWER_KEY_PAT.match(lines[i].strip()):
            trailing_start = i
        else:
            break
    cleaned = []
    for i, line in enumerate(lines):
        stripped = line.strip()
        if any(pat.match(stripped) for pat in _INSTRUCTION_PATS):
            continue
        if i >= trailing_start and _ANSWER_KEY_PAT.match(stripped):
            continue
        cleaned.append(line)
    return '\n'.join(cleaned).strip()


def is_placeholder_question(q: dict) -> bool:
    accepts = q.get("shortAnswerAcceptTexts", [])
    regex = q.get("shortAnswerAcceptRegex", [])
    return accepts == ["(answer)"] and regex == [".*"]


def is_tfng_all_true(questions: list) -> bool:
    tfng_qs = [q for q in questions if q.get("type") == "TRUE_FALSE_NOT_GIVEN"]
    if len(tfng_qs) < 2:
        return False
    true_count = sum(
        1 for q in tfng_qs
        if any(o.get("isCorrect") and "TRUE" in o.get("contentMd", "").upper()
               for o in q.get("options", []))
    )
    return (true_count / len(tfng_qs)) >= 0.9


def is_prompt_not_a_question(q: dict) -> bool:
    if q.get("type") != "SHORT_ANSWER":
        return False
    prompt = q.get("promptMd", "")
    return not bool(_QUESTION_KEYWORDS.search(prompt))


def has_broken_matching(questions: list) -> bool:
    """True if any MATCHING question has garbage match values (single chars, yes/no)."""
    _GARBAGE = {'i', 'ii', 'yes', 'no', 'true', 'false', ''}
    for q in questions:
        if q.get("type") not in ("MATCHING_HEADING", "MATCHING_INFORMATION"):
            continue
        pairs = q.get("matchPairs", {})
        if not pairs:
            continue
        values = [str(v).strip().lower() for v in pairs.values()]
        if any(len(v) < 3 or v in _GARBAGE for v in values):
            return True
    return False


# ── Pipeline class ────────────────────────────────

class CleanupPassA:
    def __init__(self, dry_run=True, stages=None):
        self.dry_run = dry_run
        self.stages = stages  # None = all stages
        self.report = {
            "run_date": datetime.now(timezone.utc).isoformat(),
            "mode": "dry_run" if dry_run else "execute",
            "stages_run": stages or "all",
        }

    def should_run(self, stage_num):
        return self.stages is None or stage_num in self.stages

    def save(self, path, data):
        """Write JSON, skipped in dry-run."""
        if not self.dry_run:
            path.write_text(json.dumps(data, indent=2, ensure_ascii=False))

    def move(self, src, dst_dir, reason=None):
        """Move file to destination dir, skipped in dry-run."""
        if not self.dry_run:
            dst_dir.mkdir(parents=True, exist_ok=True)
            dst = dst_dir / src.name
            shutil.move(str(src), str(dst))

    def run(self):
        if self.should_run(1): self.stage_1_jackrong_swap()
        if self.should_run(2): self.stage_2_lijinyang_remove()
        if self.should_run(3): self.stage_3_hadeelbkh_extract()
        if self.should_run(4): self.stage_4_feedback_cleanup()
        if self.should_run(5): self.stage_5_band_validation()
        if self.should_run(6): self.stage_6_domain_purge()
        if self.should_run(7): self.stage_7_question_passage_fix()
        self._finalize_report()
        print(f"\nReport saved: {REPORT_PATH}")

    def _finalize_report(self):
        essay_files = list(ESSAYS_DIR.glob("*.json"))
        tiers = defaultdict(int)
        for f in essay_files:
            try:
                d = json.loads(f.read_text())
                tiers[d.get("quality_tier", "unknown")] += 1
            except Exception:
                pass
        self.report["final_summary"] = {
            "essays_total": len(essay_files),
            "essays_complete": tiers.get("complete", 0),
            "essays_scored": tiers.get("scored", 0),
            "essays_band_only": tiers.get("band_only", 0),
            "essays_essay_only": tiers.get("essay_only", 0),
            "tests_valid": len(list(TESTS_VALID_DIR.glob("*.json"))),
            "tests_junk_total": len(list(TESTS_JUNK_DIR.glob("*.json"))),
        }
        REPORT_PATH.write_text(json.dumps(self.report, indent=2, ensure_ascii=False))

    # ── Stage implementations ──────────────────────

    def stage_1_jackrong_swap(self):
        stats = {"scanned": 0, "fixed": 0, "skipped": 0, "failed": 0}
        files = list(ESSAYS_DIR.glob("*.json"))
        print(f"\n[Stage 1] Jackrong field swap — {len(files)} essays to scan")

        for f in tqdm(files, desc="Stage 1"):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                if not is_jackrong(data):
                    continue
                stats["scanned"] += 1
                fixed = fix_jackrong_fields(data)
                if fixed.get("_skipped_reason"):
                    stats["skipped"] += 1
                else:
                    stats["fixed"] += 1
                    self.save(f, fixed)
            except Exception as e:
                stats["failed"] += 1
                print(f"  ERROR {f.name}: {e}")

        self.report["stage_1_jackrong"] = stats
        print(f"  → scanned={stats['scanned']} fixed={stats['fixed']} skipped={stats['skipped']} failed={stats['failed']}")

    def stage_2_lijinyang_remove(self):
        stats = {"scanned": 0, "removed": 0, "kept": 0, "failed": 0}
        files = list(ESSAYS_DIR.glob("*.json"))
        print(f"\n[Stage 2] lijinyang removal — scanning {len(files)} essays")

        for f in tqdm(files, desc="Stage 2"):
            try:
                if not f.exists():
                    continue
                data = json.loads(f.read_text(encoding="utf-8"))
                if "lijinyang" not in data.get("source_url", ""):
                    continue
                stats["scanned"] += 1
                if is_lijinyang_unrecoverable(data):
                    stats["removed"] += 1
                    self.move(f, ESSAYS_NO_SOURCE_DIR)
                else:
                    stats["kept"] += 1
            except Exception as e:
                stats["failed"] += 1
                print(f"  ERROR {f.name}: {e}")

        self.report["stage_2_lijinyang"] = stats
        print(f"  → scanned={stats['scanned']} removed={stats['removed']} kept={stats['kept']} failed={stats['failed']}")

    def stage_3_hadeelbkh_extract(self):
        stats = {"scanned": 0, "fixed": 0, "skipped": 0, "failed": 0}
        files = list(ESSAYS_DIR.glob("*.json"))
        print(f"\n[Stage 3] hadeelbkh extraction — scanning {len(files)} essays")

        for f in tqdm(files, desc="Stage 3"):
            try:
                if not f.exists():
                    continue
                data = json.loads(f.read_text(encoding="utf-8"))
                if not is_hadeelbkh_contaminated(data):
                    continue
                stats["scanned"] += 1
                fixed = extract_hadeelbkh_fields(data)
                if fixed.get("_skipped_reason"):
                    stats["skipped"] += 1
                else:
                    stats["fixed"] += 1
                    self.save(f, fixed)
            except Exception as e:
                stats["failed"] += 1
                print(f"  ERROR {f.name}: {e}")

        self.report["stage_3_hadeelbkh"] = stats
        print(f"  → scanned={stats['scanned']} fixed={stats['fixed']} skipped={stats['skipped']} failed={stats['failed']}")

    def stage_4_feedback_cleanup(self):
        stats = {"scanned": 0, "band_stripped": 0, "score_lines_removed": 0,
                 "copy_paste_downgraded": 0, "failed": 0}
        files = list(ESSAYS_DIR.glob("*.json"))
        print(f"\n[Stage 4] Feedback cleanup — {len(files)} essays")

        for f in tqdm(files, desc="Stage 4"):
            try:
                if not f.exists():
                    continue
                data = json.loads(f.read_text(encoding="utf-8"))
                cf = data.get("criteria_feedback")
                if not cf:
                    continue
                stats["scanned"] += 1
                changed = False

                new_cf = {}
                for key, val in cf.items():
                    if not val:
                        new_cf[key] = val
                        continue
                    cleaned = strip_feedback_band_prefix(val)
                    if cleaned != val:
                        stats["band_stripped"] += 1
                        changed = True
                    cleaned2 = strip_feedback_score_lines(cleaned)
                    if cleaned2 != cleaned:
                        stats["score_lines_removed"] += 1
                        changed = True
                    new_cf[key] = cleaned2

                if detect_copy_paste_feedback(new_cf):
                    stats["copy_paste_downgraded"] += 1
                    data["criteria_feedback"] = None
                    if data.get("quality_tier") == "complete":
                        data["quality_tier"] = "scored"
                    changed = True
                else:
                    data["criteria_feedback"] = new_cf

                if changed:
                    self.save(f, data)
            except Exception as e:
                stats["failed"] += 1
                print(f"  ERROR {f.name}: {e}")

        self.report["stage_4_feedback"] = stats
        print(f"  → band_stripped={stats['band_stripped']} score_lines={stats['score_lines_removed']} copypaste={stats['copy_paste_downgraded']} failed={stats['failed']}")

    def stage_5_band_validation(self):
        stats = {"scanned": 0, "flagged": 0, "downgraded": 0, "failed": 0}
        files = list(ESSAYS_DIR.glob("*.json"))
        print(f"\n[Stage 5] Band validation — {len(files)} essays")

        for f in tqdm(files, desc="Stage 5"):
            try:
                if not f.exists():
                    continue
                data = json.loads(f.read_text(encoding="utf-8"))
                if data.get("band_overall") is None:
                    continue
                stats["scanned"] += 1
                old_tier = data.get("quality_tier")
                updated = check_band_inconsistency(data)
                if updated.get("_band_inconsistency"):
                    stats["flagged"] += 1
                    if updated.get("quality_tier") != old_tier:
                        stats["downgraded"] += 1
                    self.save(f, updated)
            except Exception as e:
                stats["failed"] += 1
                print(f"  ERROR {f.name}: {e}")

        self.report["stage_5_bands"] = stats
        print(f"  → flagged={stats['flagged']} downgraded={stats['downgraded']} failed={stats['failed']}")

    def stage_6_domain_purge(self):
        stats = {"scanned": 0, "purged": 0, "by_domain": {}, "failed": 0}
        files = list(TESTS_VALID_DIR.glob("*.json"))
        print(f"\n[Stage 6] Test domain purge — {len(files)} test files")

        for f in tqdm(files, desc="Stage 6"):
            try:
                if not f.exists():
                    continue
                data = json.loads(f.read_text(encoding="utf-8"))
                url = data.get("source_reference_url", "")
                stats["scanned"] += 1
                if is_junk_domain(url) or has_non_ascii_passage(data):
                    from urllib.parse import urlparse
                    domain = urlparse(url).netloc
                    stats["purged"] += 1
                    stats["by_domain"][domain] = stats["by_domain"].get(domain, 0) + 1
                    self.move(f, TESTS_JUNK_DIR)
            except Exception as e:
                stats["failed"] += 1
                print(f"  ERROR {f.name}: {e}")

        self.report["stage_6_domains"] = stats
        print(f"  → purged={stats['purged']} domains={list(stats['by_domain'].keys())} failed={stats['failed']}")

    def stage_7_question_passage_fix(self):
        stats = {
            "scanned": 0, "placeholder_removed": 0, "tfng_files_purged": 0,
            "matching_files_purged": 0, "prompt_questions_removed": 0,
            "passages_cleaned": 0, "short_passage_purged": 0, "failed": 0
        }
        files = list(TESTS_VALID_DIR.glob("*.json"))
        print(f"\n[Stage 7] Test question/passage fix — {len(files)} test files")

        for f in tqdm(files, desc="Stage 7"):
            try:
                if not f.exists():
                    continue
                data = json.loads(f.read_text(encoding="utf-8"))
                stats["scanned"] += 1
                changed = False
                purge_file = False

                for exam in data.get("exams", []):
                    if purge_file:
                        break
                    for section in exam.get("sections", []):
                        if purge_file:
                            break
                        all_qs = section.get("questions", [])

                        # Check TFNG all-TRUE
                        if is_tfng_all_true(all_qs):
                            purge_file = True
                            stats["tfng_files_purged"] += 1
                            break

                        # Check broken MATCHING
                        if has_broken_matching(all_qs):
                            purge_file = True
                            stats["matching_files_purged"] += 1
                            break

                        # Remove placeholder + non-question prompts
                        kept_qs = []
                        for q in all_qs:
                            if is_placeholder_question(q):
                                stats["placeholder_removed"] += 1
                                changed = True
                            elif is_prompt_not_a_question(q):
                                stats["prompt_questions_removed"] += 1
                                changed = True
                            else:
                                kept_qs.append(q)
                        section["questions"] = kept_qs

                        # Clean passage
                        passage = section.get("passageMd", "")
                        if passage:
                            cleaned = clean_passage_md(passage)
                            if cleaned != passage:
                                section["passageMd"] = cleaned
                                stats["passages_cleaned"] += 1
                                changed = True
                            wc = len(cleaned.split())
                            if wc < 150:
                                purge_file = True
                                stats["short_passage_purged"] += 1
                                break

                        # Purge if no questions left
                        if not section.get("questions"):
                            purge_file = True
                            break

                if purge_file:
                    self.move(f, TESTS_JUNK_DIR)
                elif changed:
                    self.save(f, data)

            except Exception as e:
                stats["failed"] += 1
                print(f"  ERROR {f.name}: {e}")

        self.report["stage_7_questions"] = stats
        print(f"  → placeholder={stats['placeholder_removed']} tfng_purged={stats['tfng_files_purged']} "
              f"matching_purged={stats['matching_files_purged']} prompt_removed={stats['prompt_questions_removed']} "
              f"passages_cleaned={stats['passages_cleaned']} short_purged={stats['short_passage_purged']} "
              f"failed={stats['failed']}")


def main():
    parser = argparse.ArgumentParser(description="IELTS Dataset Cleanup Pass A")
    parser.add_argument("--dry-run", action="store_true", default=False,
                        help="Preview only, no file changes")
    parser.add_argument("--execute", action="store_true",
                        help="Actually apply changes")
    parser.add_argument("--stage", type=int, nargs="+",
                        help="Run specific stage(s) only (e.g. --stage 1 2)")
    args = parser.parse_args()

    dry_run = not args.execute
    pipeline = CleanupPassA(dry_run=dry_run, stages=args.stage)
    mode = "DRY RUN" if dry_run else "EXECUTE"
    print(f"Cleanup Pass A [{mode}] — stages: {args.stage or 'all'}")
    pipeline.run()


if __name__ == "__main__":
    main()
