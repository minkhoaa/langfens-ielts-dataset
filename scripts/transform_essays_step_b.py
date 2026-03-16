#!/usr/bin/env python3
"""
Step B: Fix missing fields from Step A with improved extraction.
- lijinyang0226: Calculate overall band from criteria bands
- hadeelbkh/vietanh0802: Parse [INST] format for criteria
- chillies: Fix edge case band extraction
- hai2131/Binhminh1210: No band info available — flag as needs_band_annotation
"""
import json
import re
from pathlib import Path
from collections import Counter
from datetime import datetime, timezone

CLEAN_DIR = Path(__file__).parent.parent / "essays_clean"
ORIG_DIR = Path(__file__).parent.parent / "essays" / "valid"
REPORT_PATH = Path(__file__).parent.parent / "essays_transform_report_step_b.json"

# ──────────────────────────────────────────────
# Enhanced parsers for specific sources
# ──────────────────────────────────────────────

def extract_lijinyang_bands(explanation: str) -> dict:
    """Parse lijinyang0226 format: ### Task Achievement: ... Suggested Band Score: X"""
    bands = {}

    # Split into sections by ### headers
    sections = re.split(r'###\s+', explanation)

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
            # Find band score in this section
            m = re.search(r'(?:Suggested\s+)?Band\s+Score[^:]*?:\s*(\d+\.?\d*)', section, re.I)
            if m:
                try:
                    score = float(m.group(1))
                    if 0 <= score <= 9:
                        bands[key] = score
                except ValueError:
                    pass

    return bands


def extract_lijinyang_feedback(explanation: str) -> dict:
    """Parse lijinyang0226 criteria feedback from ### headers."""
    feedback = {}
    sections = re.split(r'###\s+', explanation)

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
            # Remove the header and suggested band line
            text = re.sub(r'^.*?:?\s*\n', '', section, count=1)
            text = re.sub(r'-?\s*Suggested\s+Band\s+Score.*$', '', text, flags=re.I | re.MULTILINE)
            text = text.strip()
            if len(text) > 20:
                feedback[key] = text

    return feedback


def extract_inst_format(explanation: str) -> dict:
    """Parse [INST] format (hadeelbkh, vietanh0802) for criteria and bands."""
    result = {'bands': {}, 'feedback': {}}

    # Remove instruction wrapper
    text = re.sub(r'</?s>', '', explanation)
    text = re.sub(r'\[/?INST\]', '', text)
    text = re.sub(r'\*\*Model\s+Answer:\*\*\s*\n?', '', text, flags=re.I)

    # Look for criteria sections with scores
    criteria_map = {
        'task_response': r'(?:Task\s+(?:Response|Achievement))',
        'coherence': r'(?:Coherence\s+and\s+Cohesion)',
        'lexical': r'(?:Lexical\s+Resource)',
        'grammar': r'(?:Grammatical\s+Range\s+and\s+Accuracy)',
    }

    for key, pattern in criteria_map.items():
        # Find section: "1. Task Response" or "**Task Response:**" etc.
        section_re = re.compile(
            rf'(?:\d+\.\s*)?(?:\*\*)?{pattern}(?:\*\*)?\s*:?\s*\n(.*?)(?=(?:\d+\.\s*)?(?:\*\*)?(?:Task|Coherence|Lexical|Grammatical|Overall|$))',
            re.S | re.I
        )
        m = section_re.search(text)
        if m:
            section_text = m.group(1).strip()

            # Extract band score from section
            band_m = re.search(r'(?:Score|Band)[:\s]*(\d+\.?\d*)', section_text, re.I)
            if band_m:
                try:
                    score = float(band_m.group(1))
                    if 0 <= score <= 9:
                        result['bands'][key] = score
                except ValueError:
                    pass

            # Extract feedback text (remove score line)
            fb = re.sub(r'.*(?:Score|Band)[:\s]*\d+\.?\d*.*\n?', '', section_text, flags=re.I)
            fb = fb.strip()
            if len(fb) > 20:
                result['feedback'][key] = fb

    # Overall band
    overall_m = re.search(r"Overall\s+(?:Band\s+)?Score['\"]?\s*:?\s*(\d+\.?\d*)", text, re.I)
    if overall_m:
        try:
            result['overall'] = float(overall_m.group(1))
        except ValueError:
            pass

    return result


def extract_chillies_band(explanation: str) -> float | None:
    """More aggressive band extraction for chillies format."""
    patterns = [
        re.compile(r'\*\*Band\s+Score:\s*(\d+\.?\d*)\*\*', re.I),
        re.compile(r'Band\s+Score:\s*(\d+\.?\d*)', re.I),
        re.compile(r'Band\s*:\s*(\d+\.?\d*)', re.I),
        re.compile(r'Score:\s*(\d+\.?\d*)', re.I),
        re.compile(r'band\s+(\d+\.?\d*)', re.I),
    ]
    for pat in patterns:
        m = pat.search(explanation[:500])  # band usually in first 500 chars
        if m:
            try:
                score = float(m.group(1))
                if 1.0 <= score <= 9.0:
                    return score
            except ValueError:
                pass
    return None


def calculate_overall_from_criteria(bands: dict) -> float | None:
    """Calculate overall band as average of criteria bands (IELTS standard)."""
    if len(bands) < 2:
        return None
    values = list(bands.values())
    avg = sum(values) / len(values)
    # IELTS rounds to nearest 0.5
    return round(avg * 2) / 2


def detect_source(source_url: str) -> str:
    """Detect which HF dataset source this is from."""
    if 'hf://' in source_url:
        return source_url.split('hf://')[1].split('/')[0]
    if 'huggingface.co/datasets/' in source_url:
        return source_url.split('huggingface.co/datasets/')[1].split('/')[0]
    return 'web'


def level_from_band(band: float | None) -> str:
    if band is None: return 'B2'
    if band >= 8.0: return 'C2'
    if band >= 7.0: return 'C1'
    if band >= 5.5: return 'B2'
    if band >= 4.0: return 'B1'
    if band >= 3.0: return 'A2'
    return 'A1'


def main():
    print("Step B: Fixing missing fields with improved extraction...")

    stats = {
        'total': 0,
        'already_complete': 0,
        'fixed_band': 0,
        'fixed_criteria_fb': 0,
        'fixed_criteria_band': 0,
        'still_missing_band': 0,
        'still_missing_criteria': 0,
        'sources_fixed': Counter(),
    }

    files = sorted(CLEAN_DIR.glob('*.json'))
    total = len(files)

    for i, fpath in enumerate(files):
        if i % 5000 == 0:
            print(f"  Processing {i}/{total}...")

        stats['total'] += 1
        data = json.loads(fpath.read_text(encoding='utf-8'))

        # Skip if already complete
        has_band = data.get('band_overall') is not None
        has_criteria_fb = data.get('criteria_feedback') is not None
        has_criteria_band = data.get('band_task_response') is not None

        if has_band and has_criteria_fb and has_criteria_band:
            stats['already_complete'] += 1
            continue

        # Get original explanation for re-parsing
        orig_file = ORIG_DIR / fpath.name
        if not orig_file.exists():
            continue

        orig_data = json.loads(orig_file.read_text(encoding='utf-8'))
        explanation = orig_data['exams'][0]['sections'][0]['questions'][0].get('explanationMd', '') or ''
        source = detect_source(data.get('source_url', ''))

        modified = False

        # ── Source-specific extraction ──

        if source == 'lijinyang0226':
            if not has_criteria_band:
                bands = extract_lijinyang_bands(explanation)
                if bands:
                    data['band_task_response'] = bands.get('task_response')
                    data['band_coherence'] = bands.get('coherence')
                    data['band_lexical'] = bands.get('lexical')
                    data['band_grammar'] = bands.get('grammar')
                    stats['fixed_criteria_band'] += 1
                    modified = True

                    if not has_band and len(bands) >= 2:
                        data['band_overall'] = calculate_overall_from_criteria(bands)
                        if data['band_overall']:
                            data['level'] = level_from_band(data['band_overall'])
                            stats['fixed_band'] += 1

            if not has_criteria_fb:
                fb = extract_lijinyang_feedback(explanation)
                if fb:
                    data['criteria_feedback'] = fb
                    stats['fixed_criteria_fb'] += 1
                    modified = True

        elif source in ('hadeelbkh', 'vietanh0802'):
            result = extract_inst_format(explanation)

            if not has_criteria_band and result['bands']:
                data['band_task_response'] = result['bands'].get('task_response')
                data['band_coherence'] = result['bands'].get('coherence')
                data['band_lexical'] = result['bands'].get('lexical')
                data['band_grammar'] = result['bands'].get('grammar')
                stats['fixed_criteria_band'] += 1
                modified = True

            if not has_band:
                if result.get('overall'):
                    data['band_overall'] = result['overall']
                    data['level'] = level_from_band(data['band_overall'])
                    stats['fixed_band'] += 1
                    modified = True
                elif result['bands'] and len(result['bands']) >= 2:
                    data['band_overall'] = calculate_overall_from_criteria(result['bands'])
                    if data['band_overall']:
                        data['level'] = level_from_band(data['band_overall'])
                        stats['fixed_band'] += 1
                        modified = True

            if not has_criteria_fb and result['feedback']:
                data['criteria_feedback'] = result['feedback']
                stats['fixed_criteria_fb'] += 1
                modified = True

        elif source == 'chillies':
            if not has_band:
                band = extract_chillies_band(explanation)
                if band:
                    data['band_overall'] = band
                    data['level'] = level_from_band(band)
                    stats['fixed_band'] += 1
                    modified = True

        elif source == 'Jackrong':
            # Jackrong has structured format with ### headers and emojis
            result = extract_inst_format(explanation)
            if not has_criteria_band and result['bands']:
                data['band_task_response'] = result['bands'].get('task_response')
                data['band_coherence'] = result['bands'].get('coherence')
                data['band_lexical'] = result['bands'].get('lexical')
                data['band_grammar'] = result['bands'].get('grammar')
                stats['fixed_criteria_band'] += 1
                modified = True

            if not has_criteria_fb and result['feedback']:
                data['criteria_feedback'] = result['feedback']
                stats['fixed_criteria_fb'] += 1
                modified = True

        else:
            # Generic: try all extraction methods
            if not has_band:
                band = extract_chillies_band(explanation)
                if band:
                    data['band_overall'] = band
                    data['level'] = level_from_band(band)
                    stats['fixed_band'] += 1
                    modified = True

            if not has_criteria_band:
                bands = extract_lijinyang_bands(explanation)
                if not bands:
                    inst = extract_inst_format(explanation)
                    bands = inst['bands']
                if bands:
                    data['band_task_response'] = bands.get('task_response')
                    data['band_coherence'] = bands.get('coherence')
                    data['band_lexical'] = bands.get('lexical')
                    data['band_grammar'] = bands.get('grammar')
                    stats['fixed_criteria_band'] += 1
                    modified = True

                    if not has_band and not data.get('band_overall') and len(bands) >= 2:
                        data['band_overall'] = calculate_overall_from_criteria(bands)
                        if data['band_overall']:
                            data['level'] = level_from_band(data['band_overall'])
                            stats['fixed_band'] += 1

            if not has_criteria_fb:
                fb = extract_lijinyang_feedback(explanation)
                if not fb:
                    inst = extract_inst_format(explanation)
                    fb = inst.get('feedback')
                if fb:
                    data['criteria_feedback'] = fb
                    stats['fixed_criteria_fb'] += 1
                    modified = True

        # Track remaining issues
        if data.get('band_overall') is None:
            stats['still_missing_band'] += 1
        if data.get('criteria_feedback') is None:
            stats['still_missing_criteria'] += 1

        if modified:
            stats['sources_fixed'][source] += 1
            fpath.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')

    # Write report
    report = {
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'total': stats['total'],
        'already_complete': stats['already_complete'],
        'fixed_band': stats['fixed_band'],
        'fixed_criteria_feedback': stats['fixed_criteria_fb'],
        'fixed_criteria_bands': stats['fixed_criteria_band'],
        'still_missing_band': stats['still_missing_band'],
        'still_missing_criteria': stats['still_missing_criteria'],
        'sources_fixed': dict(stats['sources_fixed'].most_common()),
    }
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')

    print()
    print("=== STEP B COMPLETE ===")
    print(f"Total processed: {stats['total']}")
    print(f"Already complete: {stats['already_complete']}")
    print(f"Fixed band scores: {stats['fixed_band']}")
    print(f"Fixed criteria feedback: {stats['fixed_criteria_fb']}")
    print(f"Fixed criteria bands: {stats['fixed_criteria_band']}")
    print(f"Still missing band: {stats['still_missing_band']}")
    print(f"Still missing criteria: {stats['still_missing_criteria']}")
    print()
    print("Fixed by source:")
    for src, count in stats['sources_fixed'].most_common():
        print(f"  {src}: {count}")
    print()
    print(f"Report: {REPORT_PATH}")


if __name__ == '__main__':
    main()
