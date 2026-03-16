#!/usr/bin/env python3
"""
Step A: Transform 46,975 essay files into clean RAG-ready format.
Extracts: topic, essay_text, band scores, criteria feedback via regex.
Files that can't be fully parsed are flagged for Step B (Claude review).
"""
import json
import re
import uuid
import hashlib
from pathlib import Path
from collections import Counter, defaultdict
from datetime import datetime, timezone

# ──────────────────────────────────────────────
# Paths
# ──────────────────────────────────────────────
INPUT_DIR = Path(__file__).parent.parent / "essays" / "valid"
OUTPUT_DIR = Path(__file__).parent.parent / "essays_clean"
NEEDS_REVIEW_DIR = Path(__file__).parent.parent / "essays_needs_review"
REPORT_PATH = Path(__file__).parent.parent / "essays_transform_report.json"

OUTPUT_DIR.mkdir(exist_ok=True)
NEEDS_REVIEW_DIR.mkdir(exist_ok=True)

# ──────────────────────────────────────────────
# Regex patterns for extraction
# ──────────────────────────────────────────────

# Band score patterns (ordered by specificity)
BAND_PATTERNS = [
    re.compile(r'\*\*Band\s+Score:\s*(\d+\.?\d*)\*\*', re.I),
    re.compile(r'Overall\s+Band\s+Score:\s*\*?\*?(\d+\.?\d*)\*?\*?', re.I),
    re.compile(r'Overall\s+Score:\s*\*?\*?(\d+\.?\d*)\*?\*?', re.I),
    re.compile(r'Band\s+(\d+\.?\d*)\s*[\)\]\n\r]', re.I),
]

BAND_FROM_TITLE = re.compile(r'Band\s+(\d+\.?\d*)', re.I)

# Criteria patterns
CRITERIA_PATTERNS = {
    'task_response': [
        re.compile(r'\*\*Task\s+(?:Achievement|Response)\s*(?:\(.*?\))?\s*:?\*\*[:\s]*(.+?)(?=\*\*(?:Coherence|Lexical|Grammatical|Suggested|$))', re.S | re.I),
        re.compile(r'Task\s+(?:Achievement|Response)\s*(?:\(.*?\))?\s*:\s*(.+?)(?=Coherence|Lexical|Grammatical|Suggested|$)', re.S | re.I),
    ],
    'coherence': [
        re.compile(r'\*\*Coherence\s+and\s+Cohesion\s*(?:\(.*?\))?\s*:?\*\*[:\s]*(.+?)(?=\*\*(?:Lexical|Grammatical|Task|Suggested|$))', re.S | re.I),
        re.compile(r'Coherence\s+and\s+Cohesion\s*(?:\(.*?\))?\s*:\s*(.+?)(?=Lexical|Grammatical|Task|Suggested|$)', re.S | re.I),
    ],
    'lexical': [
        re.compile(r'\*\*Lexical\s+Resource\s*(?:\(.*?\))?\s*:?\*\*[:\s]*(.+?)(?=\*\*(?:Grammatical|Coherence|Task|Suggested|$))', re.S | re.I),
        re.compile(r'Lexical\s+Resource\s*(?:\(.*?\))?\s*:\s*(.+?)(?=Grammatical|Coherence|Task|Suggested|$)', re.S | re.I),
    ],
    'grammar': [
        re.compile(r'\*\*Grammatical\s+Range\s+and\s+Accuracy\s*(?:\(.*?\))?\s*:?\*\*[:\s]*(.+?)(?=\*\*(?:Overall|Suggested|Task|Coherence|Lexical|$))', re.S | re.I),
        re.compile(r'Grammatical\s+Range\s+and\s+Accuracy\s*(?:\(.*?\))?\s*:\s*(.+?)(?=Overall|Suggested|Task|Coherence|Lexical|$)', re.S | re.I),
    ],
}

# Criteria band score patterns
CRITERIA_BAND_PATTERNS = {
    'task_response': [
        re.compile(r'Suggested\s+Band\s+Score\s*(?:\(Task\s+(?:Achievement|Response)\))?\s*:?\s*(\d+\.?\d*)', re.I),
        re.compile(r'Task\s+(?:Achievement|Response).*?:\s*(\d+\.?\d*)', re.I),
    ],
    'coherence': [
        re.compile(r'Suggested\s+Band\s+Score\s*(?:\(Coherence\s+and\s+Cohesion\))?\s*:?\s*(\d+\.?\d*)', re.I),
        re.compile(r'Coherence\s+and\s+Cohesion.*?:\s*(\d+\.?\d*)', re.I),
    ],
    'lexical': [
        re.compile(r'Suggested\s+Band\s+Score\s*(?:\(Lexical\s+Resource\))?\s*:?\s*(\d+\.?\d*)', re.I),
        re.compile(r'Lexical\s+Resource.*?:\s*(\d+\.?\d*)', re.I),
    ],
    'grammar': [
        re.compile(r'Suggested\s+Band\s+Score\s*(?:\(Grammatical.*?\))?\s*:?\s*(\d+\.?\d*)', re.I),
        re.compile(r'Grammatical\s+Range\s+and\s+Accuracy.*?:\s*(\d+\.?\d*)', re.I),
    ],
}

# Model answer extraction
MODEL_ANSWER_RE = re.compile(r'\*\*Model\s+Answer:\*\*\s*\n\s*\n?(.*)', re.S | re.I)

# Embedded essay in vietanh0802 format
EMBEDDED_ESSAY_RE = re.compile(r'###\s*Essay:\s*\n(.*?)(?=###|\Z)', re.S)
EMBEDDED_PROMPT_RE = re.compile(r'###\s*Prompt:\s*\n(.*?)(?=###)', re.S)

# Clean up patterns
THINK_TAG_RE = re.compile(r'<think>.*?</think>', re.S)
INST_TAG_RE = re.compile(r'<s>\[INST\].*?\[/INST\]', re.S)
LEADING_STARS_RE = re.compile(r'^\s*\*\*Model\s+Answer:\*\*\s*\n?', re.I)

# Task type detection
TASK1_KEYWORDS = ['diagram', 'graph', 'chart', 'table', 'map', 'process', 'pie chart',
                  'bar chart', 'line graph', 'flow chart', 'bar graph', 'percentage',
                  'the figure', 'the table', 'the chart', 'the diagram', 'the map',
                  'the graph', 'the pie', 'the bar', 'the line', 'illustrates',
                  'task 1', 'task1']


def extract_band_overall(explanation: str, title: str) -> float | None:
    """Extract overall band score from explanationMd or title."""
    for pat in BAND_PATTERNS:
        m = pat.search(explanation)
        if m:
            try:
                score = float(m.group(1))
                if 0 <= score <= 9:
                    return score
            except ValueError:
                pass

    # Fallback: from title
    m = BAND_FROM_TITLE.search(title)
    if m:
        try:
            score = float(m.group(1))
            if 0 <= score <= 9:
                return score
        except ValueError:
            pass

    return None


def extract_criteria_feedback(explanation: str) -> dict:
    """Extract 4 IELTS criteria feedback text."""
    result = {}
    for key, patterns in CRITERIA_PATTERNS.items():
        for pat in patterns:
            m = pat.search(explanation)
            if m:
                text = m.group(1).strip()
                # Clean up
                text = re.sub(r'\*\*Suggested\s+Band\s+Score.*', '', text, flags=re.S | re.I).strip()
                text = text.rstrip('*').strip()
                if len(text) > 20:  # meaningful content
                    result[key] = text
                break
    return result if result else None


def extract_criteria_bands(explanation: str) -> dict:
    """Extract individual criteria band scores."""
    # Split explanation into sections for more targeted extraction
    sections = {
        'task_response': '',
        'coherence': '',
        'lexical': '',
        'grammar': '',
    }

    # Try to split by criteria headers
    parts = re.split(r'\*\*(?:Task Achievement|Coherence and Cohesion|Lexical Resource|Grammatical Range)', explanation, flags=re.I)

    result = {}

    # Pattern: "Suggested Band Score (CriteriaName): X" or "Suggested Band Score: X"
    # We need to find these in the RIGHT section
    criteria_sections = re.split(r'\*\*(Task Achievement|Task Response|Coherence and Cohesion|Lexical Resource|Grammatical Range and Accuracy)', explanation, flags=re.I)

    current_key = None
    for part in criteria_sections:
        lower = part.strip().lower()
        if lower in ('task achievement', 'task response'):
            current_key = 'task_response'
        elif lower == 'coherence and cohesion':
            current_key = 'coherence'
        elif lower == 'lexical resource':
            current_key = 'lexical'
        elif lower == 'grammatical range and accuracy':
            current_key = 'grammar'
        elif current_key:
            # Search for band score in this section
            band_match = re.search(r'(?:Suggested\s+)?Band\s+Score[^:]*:\s*(\d+\.?\d*)', part, re.I)
            if not band_match:
                band_match = re.search(r':\s*(\d+\.?\d*)\s*$', part.strip(), re.MULTILINE)
            if band_match:
                try:
                    score = float(band_match.group(1))
                    if 0 <= score <= 9:
                        result[current_key] = score
                except ValueError:
                    pass
            current_key = None

    return result if result else None


def extract_essay_text(explanation: str, blank_accept: str) -> str | None:
    """Extract the actual essay text from explanationMd."""
    text = explanation

    # Remove <think> tags
    text = THINK_TAG_RE.sub('', text)

    # Try to find essay in vietanh0802 format: ### Essay:\n...
    m = EMBEDDED_ESSAY_RE.search(text)
    if m:
        essay = m.group(1).strip()
        # Clean up instruction tuning artifacts
        essay = re.sub(r'</?s>', '', essay)
        essay = re.sub(r'\[/?INST\]', '', essay)
        essay = essay.strip()
        if len(essay) > 50:
            return essay

    # Standard format: **Model Answer:**\n\nessay text
    m = MODEL_ANSWER_RE.search(text)
    if m:
        essay = m.group(1).strip()
        # Remove <think> and instruction artifacts
        essay = THINK_TAG_RE.sub('', essay)
        essay = re.sub(r'</?s>', '', essay)
        essay = re.sub(r'\[/?INST\]', '', essay)

        # Check if essay starts with criteria feedback (lijinyang0226 format)
        if essay.startswith('**Task Achievement') or essay.startswith('**Task Response'):
            # No actual essay here, just feedback
            # Fall back to blankAcceptTexts
            if blank_accept and len(blank_accept) > 50:
                return blank_accept
            return None

        # Remove leading examiner intro if present
        essay = re.sub(r'^###?\s*Introduction\s*\n.*?\n###?\s*Topic\s*\n.*?\n', '', essay, flags=re.S | re.I)
        essay = re.sub(r'^###?\s*Introduction\s*\n.*?\n', '', essay, flags=re.S | re.I)

        # Clean up markdown artifacts
        essay = essay.strip()
        if len(essay) > 50:
            return essay

    # Fallback: use blankAcceptTexts (may be truncated)
    if blank_accept and len(blank_accept) > 50:
        return blank_accept

    return None


def extract_topic(prompt_md: str, explanation: str, title: str) -> str | None:
    """Extract the essay topic/question."""
    topic = prompt_md or ''

    # Remove blank markers
    topic = re.sub(r'_{3,}', '', topic).strip()

    # Remove generic prefixes
    topic = re.sub(r'^IELTS\s+(?:Writing\s+)?(?:Task\s+\d\s*:?\s*)?', '', topic, flags=re.I).strip()
    topic = re.sub(r'^IELTS\s+Essay\s+#\d+\s+from\s+\S+\s*', '', topic, flags=re.I).strip()

    # If prompt is the evaluation instruction (lijinyang0226), extract from explanation
    if topic.startswith('Based on the IELTS writing scoring criteria'):
        # Try to get topic from embedded prompt in explanation
        m = EMBEDDED_PROMPT_RE.search(explanation)
        if m:
            topic = m.group(1).strip()

    # If still empty or too short, try from title
    if len(topic) < 20:
        t = title
        t = re.sub(r'\(Band\s+\d+\.?\d*.*?\)', '', t, flags=re.I).strip()
        t = re.sub(r'^IELTS\s+(?:Writing\s+)?(?:Task\s+\d\s*:?\s*)?', '', t, flags=re.I).strip()
        t = re.sub(r'[\n\r]+', ' ', t).strip()
        if len(t) > 20:
            topic = t

    return topic.strip() if topic and len(topic) > 10 else None


def detect_task_type(topic: str, essay: str) -> str:
    """Detect if this is Task 1 or Task 2."""
    combined = (topic or '').lower() + ' ' + (essay or '')[:200].lower()
    for kw in TASK1_KEYWORDS:
        if kw in combined:
            return 'TASK_1'
    return 'TASK_2'


def detect_level_from_band(band: float | None) -> str:
    """Map IELTS band score to CEFR level."""
    if band is None:
        return 'B2'  # default
    if band >= 8.0:
        return 'C2'
    if band >= 7.0:
        return 'C1'
    if band >= 5.5:
        return 'B2'
    if band >= 4.0:
        return 'B1'
    if band >= 3.0:
        return 'A2'
    return 'A1'


def transform_essay(data: dict) -> tuple[dict | None, list[str]]:
    """Transform a single essay file. Returns (clean_data, issues)."""
    issues = []

    exam = data.get('exams', [{}])[0]
    section = exam.get('sections', [{}])[0]
    question = section.get('questions', [{}])[0]

    title = exam.get('title', '')
    explanation = question.get('explanationMd', '') or ''
    prompt_md = question.get('promptMd', '') or ''
    source_url = data.get('source_reference_url', '')

    # Get blankAcceptTexts fallback
    bat = question.get('blankAcceptTexts', {}) or {}
    blank_accept = ''
    if '0' in bat and bat['0']:
        blank_accept = bat['0'][0] if isinstance(bat['0'], list) else str(bat['0'])

    # ── Extract fields ──
    band_overall = extract_band_overall(explanation, title)
    if band_overall is None:
        issues.append('missing_band_overall')

    topic = extract_topic(prompt_md, explanation, title)
    if topic is None:
        issues.append('missing_topic')

    essay_text = extract_essay_text(explanation, blank_accept)
    if essay_text is None:
        issues.append('missing_essay_text')

    criteria_feedback = extract_criteria_feedback(explanation)
    if criteria_feedback is None:
        issues.append('missing_criteria_feedback')

    criteria_bands = extract_criteria_bands(explanation)
    if criteria_bands is None:
        issues.append('missing_criteria_bands')

    task_type = detect_task_type(topic, essay_text)
    level = detect_level_from_band(band_overall)
    word_count = len(essay_text.split()) if essay_text else 0

    result = {
        'id': exam.get('id', str(uuid.uuid4())),
        'source_url': source_url,
        'task_type': task_type,
        'topic': topic,
        'essay_text': essay_text,
        'word_count': word_count,
        'band_overall': band_overall,
        'band_task_response': (criteria_bands or {}).get('task_response'),
        'band_coherence': (criteria_bands or {}).get('coherence'),
        'band_lexical': (criteria_bands or {}).get('lexical'),
        'band_grammar': (criteria_bands or {}).get('grammar'),
        'criteria_feedback': criteria_feedback,
        'level': level,
        'original_explanation': explanation,  # keep for Step B review
    }

    return result, issues


def main():
    print(f"Starting transform: {INPUT_DIR}")
    print(f"Output: {OUTPUT_DIR}")
    print()

    stats = {
        'total': 0,
        'success_full': 0,    # all fields extracted
        'success_partial': 0,  # some fields missing
        'failed': 0,           # critical fields missing
        'issues': Counter(),
        'task_types': Counter(),
        'band_distribution': Counter(),
        'sources': Counter(),
    }

    files = sorted(INPUT_DIR.glob('*.json'))
    total = len(files)

    for i, fpath in enumerate(files):
        if i % 5000 == 0:
            print(f"  Processing {i}/{total}...")

        stats['total'] += 1

        try:
            data = json.loads(fpath.read_text(encoding='utf-8'))
        except Exception as e:
            stats['failed'] += 1
            stats['issues']['parse_error'] += 1
            continue

        result, issues = transform_essay(data)

        for issue in issues:
            stats['issues'][issue] += 1

        stats['task_types'][result['task_type']] += 1
        if result['band_overall']:
            stats['band_distribution'][str(result['band_overall'])] += 1

        # Classify: full / partial / needs_review
        critical_missing = 'missing_essay_text' in issues or 'missing_topic' in issues
        has_issues = len(issues) > 0

        if critical_missing:
            # Save to needs_review
            stats['failed'] += 1
            out_path = NEEDS_REVIEW_DIR / fpath.name
            result['_issues'] = issues
            result['_original_file'] = str(fpath)
        elif has_issues:
            stats['success_partial'] += 1
            out_path = OUTPUT_DIR / fpath.name
        else:
            stats['success_full'] += 1
            out_path = OUTPUT_DIR / fpath.name

        # Remove original_explanation for clean files (save space)
        if not critical_missing:
            del result['original_explanation']

        out_path.write_text(
            json.dumps(result, ensure_ascii=False, indent=2),
            encoding='utf-8'
        )

    # Write report
    report = {
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'total_processed': stats['total'],
        'success_full': stats['success_full'],
        'success_partial': stats['success_partial'],
        'needs_review': stats['failed'],
        'issues': dict(stats['issues'].most_common()),
        'task_types': dict(stats['task_types'].most_common()),
        'band_distribution': dict(sorted(stats['band_distribution'].items(), key=lambda x: float(x[0]))),
    }
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')

    print()
    print("=== TRANSFORM COMPLETE ===")
    print(f"Total: {stats['total']}")
    print(f"Full success: {stats['success_full']}")
    print(f"Partial (missing some fields): {stats['success_partial']}")
    print(f"Needs review: {stats['failed']}")
    print()
    print("Issues breakdown:")
    for issue, count in stats['issues'].most_common():
        print(f"  {issue}: {count}")
    print()
    print(f"Report saved to: {REPORT_PATH}")


if __name__ == '__main__':
    main()
