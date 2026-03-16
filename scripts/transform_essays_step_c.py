#!/usr/bin/env python3
"""
Step C: Recover missing band scores from original HuggingFace data + improved regex.

Strategies:
1. hai2131      — rawFields.overall_band_score + criteria scores from HF data
2. Binhminh1210 — rawFields.TA_Score/CC_Score/LR_Score/GA_Score from HF data
3. chillies     — content.bandScore from HF data
4. vietanh0802  — Better regex: "band score is/of X" in explanationMd
5. lijinyang0226— Fix ** headers + "score for the essay is X" in explanationMd
6. hadeelbkh    — Inline format: **Task Response**: 4.0 in explanationMd
7. 123Harr      — No data (flag as essay_only)
"""
import json
import re
import sys
from pathlib import Path
from collections import Counter
from datetime import datetime, timezone

CLEAN_DIR = Path(__file__).parent.parent / "essays_clean"
ORIG_DIR = Path(__file__).parent.parent / "essays" / "valid"
HF_DIR = Path(__file__).parent.parent / "hf_datasets"
REPORT_PATH = Path(__file__).parent.parent / "essays_transform_report_step_c.json"


def level_from_band(band: float | None) -> str:
    if band is None: return 'B2'
    if band >= 8.0: return 'C2'
    if band >= 7.0: return 'C1'
    if band >= 5.5: return 'B2'
    if band >= 4.0: return 'B1'
    if band >= 3.0: return 'A2'
    return 'A1'


def round_band(avg: float) -> float:
    """IELTS rounds to nearest 0.5."""
    return round(avg * 2) / 2


def normalize_text(text: str) -> str:
    """Normalize text for fuzzy matching: lowercase, collapse whitespace, strip punctuation edges."""
    text = text.lower().strip()
    text = re.sub(r'\s+', ' ', text)
    return text[:300]


# ──────────────────────────────────────────────
# Strategy 1: hai2131 — HF rawFields
# ──────────────────────────────────────────────

def build_hai2131_index() -> dict:
    """Build essay fingerprint → scores index from HF hai2131 data."""
    hf_path = HF_DIR / "hai2131__IELTS-essays-task-1"
    if not hf_path.exists():
        return {}

    index = {}
    for f in hf_path.glob("*.json"):
        try:
            data = json.loads(f.read_text(encoding='utf-8'))
            raw = data.get('metadata', {}).get('rawFields', {})
            essay = data.get('content', {}).get('sampleAnswer', '')
            if not essay:
                continue

            fp = normalize_text(essay)
            scores = {}

            overall = raw.get('overall_band_score')
            if overall:
                try:
                    scores['overall'] = float(overall)
                except (ValueError, TypeError):
                    pass

            for hf_key, our_key in [
                ('task_response_score', 'task_response'),
                ('coherence_cohesion_score', 'coherence'),
                ('lexical_resource_score', 'lexical'),
                ('grammatical_range_accuracy_score', 'grammar'),
            ]:
                val = raw.get(hf_key)
                if val:
                    try:
                        scores[our_key] = float(val)
                    except (ValueError, TypeError):
                        pass

            # Also get criteria descriptions as feedback
            feedback = {}
            for hf_key, our_key in [
                ('task_response_description', 'task_response'),
                ('coherence_cohesion_description', 'coherence'),
                ('lexical_resource_description', 'lexical'),
                ('grammatical_range_accuracy_description', 'grammar'),
            ]:
                val = raw.get(hf_key)
                if val and len(val) > 20:
                    feedback[our_key] = val

            if scores:
                scores['feedback'] = feedback
                # Also store the subject (prompt/topic)
                subject = raw.get('subject', '')
                if subject:
                    scores['topic'] = subject
                index[fp] = scores
        except Exception:
            continue

    return index


# ──────────────────────────────────────────────
# Strategy 2: Binhminh1210 — HF rawFields
# ──────────────────────────────────────────────

def build_binhminh_index() -> dict:
    """Build essay fingerprint → scores index from HF Binhminh1210 data."""
    hf_path = HF_DIR / "Binhminh1210__ieltswriting_aiannotatedgradingtask"
    if not hf_path.exists():
        return {}

    index = {}
    for f in hf_path.glob("*.json"):
        try:
            data = json.loads(f.read_text(encoding='utf-8'))
            raw = data.get('metadata', {}).get('rawFields', {})
            essay = data.get('content', {}).get('sampleAnswer', '')
            if not essay:
                continue

            fp = normalize_text(essay)
            scores = {}

            for hf_key, our_key in [
                ('TA_Score', 'task_response'),
                ('CC_Score', 'coherence'),
                ('LR_Score', 'lexical'),
                ('GA_Score', 'grammar'),
            ]:
                val = raw.get(hf_key)
                if val is not None:
                    try:
                        scores[our_key] = float(val)
                    except (ValueError, TypeError):
                        pass

            if scores:
                criteria_vals = list(scores.values())
                scores['overall'] = round_band(sum(criteria_vals) / len(criteria_vals))
                index[fp] = scores
        except Exception:
            continue

    return index


# ──────────────────────────────────────────────
# Strategy 3: chillies — HF content.bandScore
# ──────────────────────────────────────────────

def build_chillies_index() -> dict:
    """Build essay fingerprint → band score from HF chillies data."""
    index = {}

    for dirname in [
        "chillies__IELTS_evaluations",
        "chillies__IELTS-writing-task-2-evaluation",
        "chillies__IELTS_essay_human_feedback",
        "chillies__DPO_ielts_writing",
    ]:
        hf_path = HF_DIR / dirname
        if not hf_path.exists():
            continue

        for f in hf_path.glob("*.json"):
            try:
                data = json.loads(f.read_text(encoding='utf-8'))
                content = data.get('content', {})
                essay = content.get('sampleAnswer', '')
                band = content.get('bandScore')
                if not essay:
                    continue

                fp = normalize_text(essay)

                scores = {}
                if band is not None:
                    try:
                        scores['overall'] = float(band)
                    except (ValueError, TypeError):
                        pass

                # Try to parse criteria from evaluation rawField (may be truncated)
                raw = data.get('metadata', {}).get('rawFields', {})
                eval_text = raw.get('evaluation', '')
                if eval_text:
                    criteria = re.findall(
                        r'Suggested Band Score \(([^)]+)\):\s*(\d+\.?\d*)',
                        eval_text, re.I
                    )
                    for name, val in criteria:
                        name_lower = name.lower()
                        try:
                            score_val = float(val)
                        except ValueError:
                            continue
                        if 'task' in name_lower:
                            scores['task_response'] = score_val
                        elif 'coherence' in name_lower:
                            scores['coherence'] = score_val
                        elif 'lexical' in name_lower:
                            scores['lexical'] = score_val
                        elif 'grammatical' in name_lower:
                            scores['grammar'] = score_val

                if scores:
                    index[fp] = scores
            except Exception:
                continue

    return index


# ──────────────────────────────────────────────
# Strategy 4: vietanh0802 — Better regex
# ──────────────────────────────────────────────

VIETANH_OVERALL_PATTERNS = [
    # "overall band score for the/this essay is (**)(X" or "would be **X"
    re.compile(r'(?:the\s+)?overall\s+band\s+score\s+(?:for\s+(?:the|this)\s+essay\s+)?(?:is|would\s+be)\s*[:\*\[\]<>()\s]*(\d+\.?\d*)', re.I),
    # "Overall Band Score of (**)(X"
    re.compile(r'overall\s+band\s+score\s+of\s*[:\*\[\]<>()\s]*(\d+\.?\d*)', re.I),
    # "Overall Band Score:**  X" or "Overall Band Score: [X" or "Overall Band Score: <X"
    re.compile(r'Overall\s+Band\s+Score\*{0,2}\s*[:]\s*[:\*\[\]<>()\s]*(\d+\.?\d*)', re.I),
    # "overall band score is **X" (direct, no "for the essay")
    re.compile(r'overall\s+(?:band\s+)?score\s+is\s*[:\*\[\]<>()\s]*(\d+\.?\d*)', re.I),
    # "the suggested band score is **X"
    re.compile(r'(?:suggested|overall)\s+(?:band\s+)?score\s+is\s*[:\*\[\]<>()\s]*(\d+\.?\d*)', re.I),
    # "a band score of X"
    re.compile(r'(?:a|the)\s+band\s+score\s+of\s*[:\*\[\]<>()\s]*(\d+\.?\d*)', re.I),
    # "deserves a (?:band )?score of X"
    re.compile(r'deserves\s+a\s+(?:band\s+)?score\s+of\s*[:\*\[\]<>()\s]*(\d+\.?\d*)', re.I),
    # "meets the requirements of a Band X"
    re.compile(r'meets\s+the\s+requirements\s+of\s+a\s+Band\s+(\d+\.?\d*)', re.I),
    # "aligns with the score of **X"
    re.compile(r'aligns\s+with\s+the\s+score\s+of\s*[:\*\[\]<>()\s]*(\d+\.?\d*)', re.I),
    # Fallback: "Overall Band Score" followed eventually by a number
    re.compile(r'Overall\s+Band\s+Score\W{0,6}(\d+\.?\d*)', re.I),
]

VIETANH_CRITERIA_PATTERNS = {
    'task_response': re.compile(
        r'(?:Task\s+(?:Response|Achievement))\s*:?\s*\n.*?(?:Suggested\s+)?Band\s+Score[:\s]*(\d+\.?\d*)',
        re.I | re.S
    ),
    'coherence': re.compile(
        r'Coherence\s+and\s+Cohesion\s*:?\s*\n.*?(?:Suggested\s+)?Band\s+Score[:\s]*(\d+\.?\d*)',
        re.I | re.S
    ),
    'lexical': re.compile(
        r'Lexical\s+Resource\s*:?\s*\n.*?(?:Suggested\s+)?Band\s+Score[:\s]*(\d+\.?\d*)',
        re.I | re.S
    ),
    'grammar': re.compile(
        r'Grammatical\s+Range\s+and\s+Accuracy\s*:?\s*\n.*?(?:Suggested\s+)?Band\s+Score[:\s]*(\d+\.?\d*)',
        re.I | re.S
    ),
}


def extract_vietanh_scores(explanation: str) -> dict:
    """Extract band scores from vietanh0802/hadeelbkh [INST] format."""
    # Strip [INST] wrappers
    text = re.sub(r'</?s>', '', explanation)
    text = re.sub(r'\[/?INST\]', '', text)

    result = {}

    # Overall band
    for pat in VIETANH_OVERALL_PATTERNS:
        m = pat.search(text)
        if m:
            try:
                score = float(m.group(1))
                if 1.0 <= score <= 9.0:
                    result['overall'] = score
                    break
            except ValueError:
                pass

    # Criteria bands
    bands = {}
    for key, pat in VIETANH_CRITERIA_PATTERNS.items():
        m = pat.search(text)
        if m:
            try:
                score = float(m.group(1))
                if 0 <= score <= 9:
                    bands[key] = score
            except ValueError:
                pass

    if bands:
        result['bands'] = bands

    # If no overall but have criteria, calculate
    if 'overall' not in result and len(bands) >= 2:
        result['overall'] = round_band(sum(bands.values()) / len(bands))

    return result


# ──────────────────────────────────────────────
# Strategy 5: lijinyang0226 — Fix ** headers
# ──────────────────────────────────────────────

def extract_lijinyang_scores(explanation: str) -> dict:
    """Extract band scores from lijinyang0226 format with ** or ## or ### headers."""
    result = {}
    bands = {}

    # Split by various header patterns: ###, ##, ** ... **
    sections = re.split(r'(?:#{2,3}\s+|\*\*)', explanation)

    for section in sections:
        lower = section.strip().lower()
        key = None
        if lower.startswith('task achievement') or lower.startswith('task response'):
            key = 'task_response'
        elif lower.startswith('coherence'):
            key = 'coherence'
        elif lower.startswith('lexical'):
            key = 'lexical'
        elif lower.startswith('grammatical'):
            key = 'grammar'

        if key:
            # Find "Suggested Band Score: X" or "Band Score: X"
            m = re.search(r'(?:Suggested\s+)?Band\s+Score[^:]*?:\s*(\d+\.?\d*)', section, re.I)
            if m:
                try:
                    score = float(m.group(1))
                    if 0 <= score <= 9:
                        bands[key] = score
                except ValueError:
                    pass

    if bands:
        result['bands'] = bands

    # Overall band — reuse the comprehensive patterns
    for pat in VIETANH_OVERALL_PATTERNS:
        m = pat.search(explanation)
        if m:
            try:
                score = float(m.group(1))
                if 1.0 <= score <= 9.0:
                    result['overall'] = score
                    break
            except ValueError:
                pass

    # Calculate overall from criteria if not found
    if 'overall' not in result and len(bands) >= 2:
        result['overall'] = round_band(sum(bands.values()) / len(bands))

    return result


# ──────────────────────────────────────────────
# Strategy 6: hadeelbkh — Inline format
# ──────────────────────────────────────────────

def extract_hadeelbkh_scores(explanation: str) -> dict:
    """Extract band scores from hadeelbkh inline format: **Task Response**: 4.0"""
    text = re.sub(r'</?s>', '', explanation)
    text = re.sub(r'\[/?INST\]', '', text)

    result = {}
    bands = {}

    inline_patterns = {
        'task_response': re.compile(r'\*\*Task\s+(?:Response|Achievement)\*\*:\s*(\d+\.?\d*)', re.I),
        'coherence': re.compile(r'\*\*Coherence\s+and\s+Cohesion\*\*:\s*(\d+\.?\d*)', re.I),
        'lexical': re.compile(r'\*\*Lexical\s+Resource\*\*:\s*(\d+\.?\d*)', re.I),
        'grammar': re.compile(r'\*\*Grammatical\s+Range\s+and\s+Accuracy\*\*:\s*(\d+\.?\d*)', re.I),
    }

    for key, pat in inline_patterns.items():
        m = pat.search(text)
        if m:
            try:
                score = float(m.group(1))
                if 0 <= score <= 9:
                    bands[key] = score
            except ValueError:
                pass

    # Also try the [INST] format parsers as fallback
    if not bands:
        vietanh_result = extract_vietanh_scores(explanation)
        if vietanh_result.get('bands'):
            bands = vietanh_result['bands']
        if 'overall' in vietanh_result:
            result['overall'] = vietanh_result['overall']

    if bands:
        result['bands'] = bands

    # Overall
    if 'overall' not in result:
        for pat in VIETANH_OVERALL_PATTERNS:
            m = pat.search(text)
            if m:
                try:
                    score = float(m.group(1))
                    if 1.0 <= score <= 9.0:
                        result['overall'] = score
                        break
                except ValueError:
                    pass

    if 'overall' not in result and len(bands) >= 2:
        result['overall'] = round_band(sum(bands.values()) / len(bands))

    return result


# ──────────────────────────────────────────────
# Main processing
# ──────────────────────────────────────────────

def detect_source(source_url: str) -> str:
    """Detect which HF dataset source this is from."""
    if not source_url:
        return 'unknown'
    for part in source_url.split('/'):
        if part and part not in ('https:', '', 'huggingface.co', 'datasets', 'hf:'):
            return part
    return 'unknown'


def main():
    print("Step C: Recovering missing band scores from HF sources + improved regex...")
    print()

    # Build HF source indexes
    print("Building HF data indexes...")
    hai2131_idx = build_hai2131_index()
    print(f"  hai2131: {len(hai2131_idx)} entries indexed")

    binhminh_idx = build_binhminh_index()
    print(f"  Binhminh1210: {len(binhminh_idx)} entries indexed")

    chillies_idx = build_chillies_index()
    print(f"  chillies: {len(chillies_idx)} entries indexed")

    print()

    stats = {
        'total': 0,
        'already_has_band': 0,
        'fixed_band': 0,
        'fixed_criteria': 0,
        'fixed_feedback': 0,
        'fixed_topic': 0,
        'still_missing': 0,
        'by_source': Counter(),
        'by_strategy': Counter(),
    }

    files = sorted(CLEAN_DIR.glob('*.json'))
    total = len(files)

    for i, fpath in enumerate(files):
        if i % 5000 == 0:
            print(f"  Processing {i}/{total}...")

        stats['total'] += 1
        data = json.loads(fpath.read_text(encoding='utf-8'))

        has_band = data.get('band_overall') is not None
        has_criteria = data.get('band_task_response') is not None
        has_feedback = data.get('criteria_feedback') is not None

        # Skip if already fully complete
        if has_band and has_criteria and has_feedback:
            stats['already_has_band'] += 1
            continue

        source_url = data.get('source_url', '')
        source = detect_source(source_url)
        essay_text = data.get('essay_text', '')
        fp = normalize_text(essay_text)

        modified = False

        # ── Strategy 1: hai2131 — HF rawFields ──
        if 'hai2131' in source_url:
            if fp in hai2131_idx:
                scores = hai2131_idx[fp]
                if not has_band and 'overall' in scores:
                    data['band_overall'] = scores['overall']
                    data['level'] = level_from_band(scores['overall'])
                    stats['fixed_band'] += 1
                    stats['by_strategy']['hai2131_hf'] += 1
                    modified = True

                if not has_criteria:
                    for key in ['task_response', 'coherence', 'lexical', 'grammar']:
                        if key in scores:
                            data[f'band_{key}'] = scores[key]
                    if any(k in scores for k in ['task_response', 'coherence', 'lexical', 'grammar']):
                        stats['fixed_criteria'] += 1
                        modified = True

                if not has_feedback and scores.get('feedback'):
                    data['criteria_feedback'] = scores['feedback']
                    stats['fixed_feedback'] += 1
                    modified = True

                # Fix topic if empty/generic
                if scores.get('topic') and (not data.get('topic') or len(data['topic']) < 20):
                    data['topic'] = scores['topic']
                    stats['fixed_topic'] += 1
                    modified = True

        # ── Strategy 2: Binhminh1210 — HF rawFields ──
        elif 'Binhminh1210' in source_url or 'binhminh1210' in source_url.lower():
            if fp in binhminh_idx:
                scores = binhminh_idx[fp]
                if not has_band and 'overall' in scores:
                    data['band_overall'] = scores['overall']
                    data['level'] = level_from_band(scores['overall'])
                    stats['fixed_band'] += 1
                    stats['by_strategy']['binhminh_hf'] += 1
                    modified = True

                if not has_criteria:
                    for key in ['task_response', 'coherence', 'lexical', 'grammar']:
                        if key in scores:
                            data[f'band_{key}'] = scores[key]
                    if any(k in scores for k in ['task_response', 'coherence', 'lexical', 'grammar']):
                        stats['fixed_criteria'] += 1
                        modified = True

        # ── Strategy 3: chillies — HF content.bandScore ──
        elif 'chillies' in source_url:
            if fp in chillies_idx:
                scores = chillies_idx[fp]
                if not has_band and 'overall' in scores:
                    data['band_overall'] = scores['overall']
                    data['level'] = level_from_band(scores['overall'])
                    stats['fixed_band'] += 1
                    stats['by_strategy']['chillies_hf'] += 1
                    modified = True

                if not has_criteria:
                    for key in ['task_response', 'coherence', 'lexical', 'grammar']:
                        if key in scores:
                            data[f'band_{key}'] = scores[key]
                    if any(k in scores for k in ['task_response', 'coherence', 'lexical', 'grammar']):
                        stats['fixed_criteria'] += 1
                        modified = True

        # ── Strategies 4-6: Regex-based extraction ──
        else:
            # Need original explanationMd for regex extraction
            orig_file = ORIG_DIR / fpath.name
            if orig_file.exists():
                try:
                    orig_data = json.loads(orig_file.read_text(encoding='utf-8'))
                    explanation = orig_data['exams'][0]['sections'][0]['questions'][0].get('explanationMd', '') or ''
                except (KeyError, IndexError, json.JSONDecodeError):
                    explanation = ''

                if explanation and (not has_band or not has_criteria):
                    scores = {}

                    if 'vietanh0802' in source_url:
                        scores = extract_vietanh_scores(explanation)
                        strategy = 'vietanh_regex'
                    elif 'lijinyang0226' in source_url:
                        scores = extract_lijinyang_scores(explanation)
                        strategy = 'lijinyang_regex'
                    elif 'hadeelbkh' in source_url:
                        scores = extract_hadeelbkh_scores(explanation)
                        strategy = 'hadeelbkh_regex'
                    else:
                        # Generic: try all extractors
                        scores = extract_vietanh_scores(explanation)
                        if not scores:
                            scores = extract_lijinyang_scores(explanation)
                        if not scores:
                            scores = extract_hadeelbkh_scores(explanation)
                        strategy = 'generic_regex'

                    if not has_band and 'overall' in scores:
                        data['band_overall'] = scores['overall']
                        data['level'] = level_from_band(scores['overall'])
                        stats['fixed_band'] += 1
                        stats['by_strategy'][strategy] += 1
                        modified = True

                    if not has_criteria and scores.get('bands'):
                        for key in ['task_response', 'coherence', 'lexical', 'grammar']:
                            if key in scores['bands']:
                                data[f'band_{key}'] = scores['bands'][key]
                        stats['fixed_criteria'] += 1
                        modified = True

        # Track remaining issues
        if data.get('band_overall') is None:
            stats['still_missing'] += 1
            stats['by_source'][source] += 1

        if modified:
            fpath.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')

    # Write report
    report = {
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'total': stats['total'],
        'already_had_band': stats['already_has_band'],
        'fixed_band': stats['fixed_band'],
        'fixed_criteria_bands': stats['fixed_criteria'],
        'fixed_feedback': stats['fixed_feedback'],
        'fixed_topic': stats['fixed_topic'],
        'still_missing_band': stats['still_missing'],
        'recovery_by_strategy': dict(stats['by_strategy'].most_common()),
        'still_missing_by_source': dict(stats['by_source'].most_common()),
    }
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')

    print()
    print("=== STEP C COMPLETE ===")
    print(f"Total processed: {stats['total']}")
    print(f"Already had band: {stats['already_has_band']}")
    print(f"Fixed band scores: {stats['fixed_band']}")
    print(f"Fixed criteria bands: {stats['fixed_criteria']}")
    print(f"Fixed feedback: {stats['fixed_feedback']}")
    print(f"Fixed topics: {stats['fixed_topic']}")
    print(f"Still missing band: {stats['still_missing']}")
    print()
    print("Recovery by strategy:")
    for strategy, count in stats['by_strategy'].most_common():
        print(f"  {strategy}: {count}")
    print()
    print("Still missing by source:")
    for src, count in stats['by_source'].most_common():
        print(f"  {src}: {count}")
    print()
    print(f"Report: {REPORT_PATH}")


if __name__ == '__main__':
    main()
