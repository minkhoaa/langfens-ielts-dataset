#!/usr/bin/env python3
"""
Generate real answer keys for placeholder IELTS test questions using Groq.

Usage:
    python scripts/generate_answer_keys.py --dry-run              # preview
    python scripts/generate_answer_keys.py --execute              # run all
    python scripts/generate_answer_keys.py --type short_answer    # only placeholders
    python scripts/generate_answer_keys.py --type tfng            # only TFNG all-true
    python scripts/generate_answer_keys.py --limit 100            # test on 100 files
"""
import argparse, json, os, re, subprocess, sys, time, uuid
from pathlib import Path

ROOT = Path(__file__).parent.parent
TESTS_JUNK_DIR = ROOT / "tests_junk"
TESTS_VALID_DIR = ROOT / "tests" / "valid"
REPORT_PATH = ROOT / "generate_answer_keys_report.json"

try:
    from tqdm import tqdm
except ImportError:
    def tqdm(it, **kw): return it

from openai import OpenAI

MODEL = "gpt-oss-120b"
CEREBRAS_BASE_URL = "https://api.cerebras.ai/v1"
CONFIDENCE_RANK = {"high": 3, "medium": 2, "low": 1}


# ── Detection ─────────────────────────────────────────

def is_placeholder_file(data: dict) -> bool:
    """True if ALL SHORT_ANSWER questions are placeholders."""
    has_short = False
    for exam in data.get("exams", []):
        for section in exam.get("sections", []):
            for q in section.get("questions", []):
                if q.get("type") == "SHORT_ANSWER":
                    has_short = True
                    texts = q.get("shortAnswerAcceptTexts", [])
                    regex = q.get("shortAnswerAcceptRegex", [])
                    if not (texts == ["(answer)"] and regex == [".*"]):
                        return False
    return has_short


def is_tfng_all_true_file(data: dict) -> bool:
    """True if file has TFNG questions and ≥90% are TRUE."""
    tfng_qs, true_count = [], 0
    for exam in data.get("exams", []):
        for section in exam.get("sections", []):
            for q in section.get("questions", []):
                if q.get("type") == "TRUE_FALSE_NOT_GIVEN":
                    tfng_qs.append(q)
                    if any(o.get("isCorrect") and "TRUE" in o.get("contentMd", "").upper()
                           for o in q.get("options", [])):
                        true_count += 1
    if not tfng_qs:
        return False
    return (true_count / len(tfng_qs)) >= 0.9


# ── SHORT_ANSWER generation ───────────────────────────

def _call_groq(client, messages, max_tokens=1024, retries=3) -> str:
    """Call Groq API with retry on rate limit errors."""
    for attempt in range(retries):
        try:
            response = client.chat.completions.create(
                model=MODEL, max_tokens=max_tokens, messages=messages,
            )
            time.sleep(0.5)  # basic rate limiting
            content = response.choices[0].message.content
            if not content:
                raise ValueError("Empty response from API")
            return content.strip()
        except Exception as e:
            err = str(e).lower()
            if "rate" in err or "429" in err or "too many" in err:
                wait = 10 * (2 ** attempt)  # 10s, 20s, 40s
                print(f"    Rate limited, waiting {wait}s (attempt {attempt+1}/{retries})")
                time.sleep(wait)
            else:
                raise
    raise RuntimeError(f"Groq API failed after {retries} retries")


def generate_short_answers(passage: str, questions: list, client) -> list:
    """Call Groq with passage + all questions. Returns list of answer dicts."""
    q_lines = "\n".join(f"{q['idx']}. {q['promptMd']}" for q in questions)
    prompt = (
        f"PASSAGE:\n{passage}\n\n"
        f"QUESTIONS:\n{q_lines}\n\n"
        "For each question, extract the EXACT phrase from the passage that answers it.\n"
        'Return JSON only: {"answers": [{"idx": N, "answer": "exact phrase", "confidence": "high|medium|low"}]}\n'
        "confidence: high=clear direct answer, medium=reasonable inference, low=unclear/not in passage"
    )
    text = _call_groq(client, [
        {"role": "system", "content": (
            "You are an IELTS reading comprehension expert. "
            "Extract precise verbatim answers from passages. Return only valid JSON."
        )},
        {"role": "user", "content": prompt},
    ])
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.MULTILINE).strip()
    data = json.loads(text)
    return data.get("answers", [])


def apply_short_answers(questions: list, answers: list, min_confidence: str = "medium") -> list:
    """Apply generated answers to questions. Skips low-confidence."""
    min_rank = CONFIDENCE_RANK.get(min_confidence, 2)
    answer_map = {a["idx"]: a for a in answers}
    for q in questions:
        if q.get("type") != "SHORT_ANSWER":
            continue
        a = answer_map.get(q["idx"])
        if not a:
            continue
        if CONFIDENCE_RANK.get(a.get("confidence", "low"), 1) < min_rank:
            continue
        q["shortAnswerAcceptTexts"] = [a["answer"]]
        q["shortAnswerAcceptRegex"] = []
    return questions


# ── TFNG regeneration ─────────────────────────────────

def generate_tfng_questions(passage: str, count: int, client) -> list:
    """Generate balanced TFNG questions from passage using Groq."""
    true_count = count // 2
    false_count = count // 2
    ng_count = count - true_count - false_count
    prompt = (
        f"PASSAGE:\n{passage}\n\n"
        f"Create {count} TRUE/FALSE/NOT GIVEN statements: "
        f"{true_count} TRUE, {false_count} FALSE, {ng_count} NOT GIVEN.\n"
        "TRUE = directly confirmed in passage. FALSE = directly contradicted. "
        "NOT GIVEN = cannot be determined.\n"
        "Statements must be natural sentences (not direct quotes from the passage).\n"
        'Return JSON only: {"questions": [{"statement": "...", "answer": "TRUE|FALSE|NOT GIVEN"}]}'
    )
    text = _call_groq(client, [
        {"role": "system", "content": (
            "You are an IELTS test designer. "
            "Create accurate TRUE/FALSE/NOT GIVEN questions. Return only valid JSON."
        )},
        {"role": "user", "content": prompt},
    ])
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.MULTILINE).strip()
    data = json.loads(text)
    return data.get("questions", [])


def build_tfng_question(idx: int, statement: str, answer: str) -> dict:
    """Build a TFNG question dict with correct option marked."""
    options = [
        {"id": str(uuid.uuid4()), "idx": i, "contentMd": label, "isCorrect": (label == answer)}
        for i, label in enumerate(["TRUE", "FALSE", "NOT GIVEN"], 1)
    ]
    return {
        "id": str(uuid.uuid4()), "idx": idx,
        "type": "TRUE_FALSE_NOT_GIVEN", "skill": "READING", "difficulty": 2,
        "promptMd": statement, "explanationMd": None,
        "options": options,
        "blankAcceptTexts": {}, "blankAcceptRegex": {},
        "matchPairs": {}, "orderCorrects": [],
        "shortAnswerAcceptTexts": [], "shortAnswerAcceptRegex": [],
    }


# ── Helpers ───────────────────────────────────────────

def validate_file(path: Path) -> bool:
    """True if file passes schema validation."""
    result = subprocess.run(
        [sys.executable, str(ROOT / "schema" / "validate_import.py"), str(path)],
        capture_output=True, text=True,
    )
    return result.returncode == 0


def has_remaining_placeholder(data: dict) -> bool:
    """True if any SHORT_ANSWER question still has placeholder answer."""
    for exam in data.get("exams", []):
        for section in exam.get("sections", []):
            for q in section.get("questions", []):
                if (q.get("shortAnswerAcceptTexts") == ["(answer)"] and
                        q.get("shortAnswerAcceptRegex") == [".*"]):
                    return True
    return False


# ── Pipeline ──────────────────────────────────────────

class AnswerKeyGenerator:
    def __init__(self, dry_run=True, type_filter=None, limit=None):
        self.dry_run = dry_run
        self.type_filter = type_filter  # "short_answer", "tfng", or None
        self.limit = limit
        self.client = OpenAI(
            base_url=CEREBRAS_BASE_URL,
            api_key=os.environ.get("CEREBRAS_API_KEY", ""),
        )
        self.report = {
            "mode": "dry_run" if dry_run else "execute",
            "short_answer": {"processed": 0, "recovered": 0, "failed": 0, "api_errors": 0},
            "tfng": {"processed": 0, "recovered": 0, "failed": 0, "api_errors": 0},
        }

    def run(self):
        files = list(TESTS_JUNK_DIR.glob("*.json"))
        if self.limit:
            files = files[:self.limit]
        print(f"Generate Answer Keys [{'DRY RUN' if self.dry_run else 'EXECUTE'}] — {len(files)} files to scan")

        for f in tqdm(files, desc="Processing"):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                if not self.type_filter or self.type_filter == "short_answer":
                    if is_placeholder_file(data):
                        self._process_short_answer(f, data)
                        continue
                if not self.type_filter or self.type_filter == "tfng":
                    if is_tfng_all_true_file(data):
                        self._process_tfng(f, data)
            except Exception as e:
                print(f"  ERROR {f.name}: {e}")

        self._save_report()

    def _process_short_answer(self, f, data):
        stats = self.report["short_answer"]
        stats["processed"] += 1
        try:
            for exam in data.get("exams", []):
                for section in exam.get("sections", []):
                    passage = section.get("passageMd", "")
                    qs = [q for q in section.get("questions", [])
                          if q.get("type") == "SHORT_ANSWER"]
                    if not qs or not passage.strip():
                        continue
                    # Skip non-English passages (Vietnamese, etc.)
                    non_ascii = sum(1 for c in passage if ord(c) > 127)
                    if non_ascii / max(len(passage), 1) > 0.10:
                        continue
                    answers = generate_short_answers(passage, qs, self.client)
                    section["questions"] = apply_short_answers(section["questions"], answers)

            # Remove ALL remaining placeholder questions, re-index, drop empty sections
            for exam in data.get("exams", []):
                kept_sections = []
                for section in exam.get("sections", []):
                    cleaned = [
                        q for q in section.get("questions", [])
                        if not (q.get("shortAnswerAcceptTexts") == ["(answer)"] and
                                q.get("shortAnswerAcceptRegex") == [".*"])
                    ]
                    if not cleaned:
                        continue  # drop sections with 0 questions
                    # Re-index questions 1..N to avoid idx gaps (validator requires gap ≤ 5)
                    for new_idx, q in enumerate(cleaned, 1):
                        q["idx"] = new_idx
                    section["questions"] = cleaned
                    kept_sections.append(section)
                exam["sections"] = kept_sections
            # Drop exams with 0 sections
            data["exams"] = [e for e in data.get("exams", []) if e.get("sections")]

            # Require at least 1 answered question to be worth recovering
            total_qs = sum(len(s.get("questions", []))
                           for e in data.get("exams", [])
                           for s in e.get("sections", []))
            if total_qs < 1:
                stats["failed"] += 1
                return

            if not self.dry_run:
                f.write_text(json.dumps(data, indent=2, ensure_ascii=False))
                if validate_file(f):
                    TESTS_VALID_DIR.mkdir(parents=True, exist_ok=True)
                    f.rename(TESTS_VALID_DIR / f.name)
                    stats["recovered"] += 1
                else:
                    stats["failed"] += 1
            else:
                stats["recovered"] += 1

        except Exception as e:
            stats["api_errors"] += 1
            print(f"  API/parse error {f.name}: {e}")

    def _process_tfng(self, f, data):
        stats = self.report["tfng"]
        stats["processed"] += 1
        try:
            for exam in data.get("exams", []):
                for section in exam.get("sections", []):
                    passage = section.get("passageMd", "")
                    tfng_qs = [q for q in section.get("questions", [])
                               if q.get("type") == "TRUE_FALSE_NOT_GIVEN"]
                    if not tfng_qs or not passage.strip():
                        continue
                    new_items = generate_tfng_questions(passage, len(tfng_qs), self.client)
                    if len(new_items) != len(tfng_qs):
                        stats["failed"] += 1
                        return
                    new_qs = [build_tfng_question(i + 1, item["statement"], item["answer"])
                              for i, item in enumerate(new_items)]
                    non_tfng = [q for q in section["questions"]
                                if q.get("type") != "TRUE_FALSE_NOT_GIVEN"]
                    section["questions"] = non_tfng + new_qs

            if not self.dry_run:
                f.write_text(json.dumps(data, indent=2, ensure_ascii=False))
                if validate_file(f):
                    TESTS_VALID_DIR.mkdir(parents=True, exist_ok=True)
                    f.rename(TESTS_VALID_DIR / f.name)
                    stats["recovered"] += 1
                else:
                    stats["failed"] += 1
            else:
                stats["recovered"] += 1

        except Exception as e:
            stats["api_errors"] += 1
            print(f"  API/parse error {f.name}: {e}")

    def _save_report(self):
        r = self.report
        total_recovered = r["short_answer"]["recovered"] + r["tfng"]["recovered"]
        valid_count = len(list(TESTS_VALID_DIR.glob("*.json")))
        r["final"] = {
            "tests_valid": valid_count + (total_recovered if self.dry_run else 0),
            "tests_junk": len(list(TESTS_JUNK_DIR.glob("*.json"))),
        }
        REPORT_PATH.write_text(json.dumps(r, indent=2, ensure_ascii=False))
        print(f"\nReport: {REPORT_PATH}")
        print(f"SHORT_ANSWER: {r['short_answer']}")
        print(f"TFNG:         {r['tfng']}")
        print(f"Tests valid (estimated): {r['final']['tests_valid']}")


def main():
    parser = argparse.ArgumentParser(description="Generate answer keys for IELTS junk tests")
    parser.add_argument("--dry-run", action="store_true", default=True)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--type", choices=["short_answer", "tfng"])
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    AnswerKeyGenerator(
        dry_run=not args.execute,
        type_filter=args.type,
        limit=args.limit,
    ).run()


if __name__ == "__main__":
    main()
