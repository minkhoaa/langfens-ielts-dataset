#!/usr/bin/env python3
"""
Re-crawl test files with short/truncated passages.
Fetches the original URL, extracts full passage, updates the test file.

Supports:
- ielts-mentor.com (requests + BS4, existing pattern)
- mini-ielts.com (requests + BS4)
- General sites (Playwright for JS-rendered pages)

Usage:
    python scripts/recrawl_passages.py [--dry-run] [--domain ielts-mentor.com]
"""
import json
import re
import sys
import time
import logging
from pathlib import Path
from datetime import datetime, timezone

import requests
from bs4 import BeautifulSoup

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
log = logging.getLogger(__name__)

RECRAWL_DIR = Path(__file__).parent.parent / "tests_needs_recrawl"
OUTPUT_DIR = Path(__file__).parent.parent / "tests" / "valid"
REPORT_PATH = Path(__file__).parent.parent / "tests_recrawl_report.json"

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                  '(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'en-US,en;q=0.5',
}

MIN_PASSAGE_WORDS = 500


# ──────────────────────────────────────────────
# Source-specific extractors
# ──────────────────────────────────────────────

def extract_ieltsmentor(url: str) -> str | None:
    """Extract reading passage from ielts-mentor.com."""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=30)
        resp.raise_for_status()
    except Exception as e:
        log.warning(f"Failed to fetch {url}: {e}")
        return None

    soup = BeautifulSoup(resp.text, 'lxml')

    article = soup.find('article')
    if not article:
        return None

    # Question/non-passage indicators
    question_pats = re.compile(
        r'Questions?\s+\d+|Do the following statements|Choose the correct letter|'
        r'Complete the (?:summary|sentences?|notes?|table|form|flow)|'
        r'Match each|Which paragraph contains|List of Headings|'
        r'TRUE\s*/\s*FALSE|YES\s*/\s*NO|You should spend about|'
        r'Reading Passage \d+|Write the correct|Click the button|'
        r'Show/\s*Hide Answers|Answer:|Rating \d|'
        r'^\d+\.\s*Section\s+[A-Z]|What steps should|'
        r'\.{4,}|boxes\s+\d+\s*[-–]|on your answer sheet',
        re.I
    )

    passage_parts = []

    # Walk through <h4> and <p> elements in order
    for elem in article.find_all(['h4', 'p']):
        text = elem.get_text(strip=True)
        if not text or len(text) < 10:
            continue

        # Stop at question-related elements
        if question_pats.search(text):
            continue

        # Skip metadata
        if text.startswith('Details') or 'Last Updated' in text or 'Written by' in text:
            continue

        # Skip answer key lines (e.g. "27.SectionA28.SectionB")
        if re.search(r'\d+\.\s*Section\s*[A-Z]', text):
            continue

        # Skip MCQ answer choices (A ... B ... C ... D ...)
        if re.match(r'^(?:\d+\.?\s+)?[A-D]\s', text) and len(text) < 200:
            continue

        # Check for paragraph letter labels: "A  Bullying can..." or "A. Bullying..."
        label_m = re.match(r'^([A-Z])\s{1,4}(.+)', text)
        if label_m:
            label = label_m.group(1)
            content = label_m.group(2).strip()
            passage_parts.append(f"**Paragraph {label}.**\n{content}")
        else:
            passage_parts.append(text)

    # Post-processing: remove noise
    cleaned = []
    for part in passage_parts:
        # Skip navigation bars
        if part.startswith('|') and '|' in part[1:]:
            continue
        # Skip short MCQ-looking lines at the end
        if re.match(r'^[A-E]\s+\w', part) and len(part.split()) < 30:
            continue
        # Skip lines that are just answer options lists (A. xxx B. xxx C. xxx D. xxx)
        if re.search(r'[A-D]\.\s+\w.*[A-D]\.\s+\w', part) and len(part.split()) < 40:
            continue
        cleaned.append(part)

    passage = '\n\n'.join(cleaned)
    return passage if len(passage.split()) >= 100 else None


def extract_miniielts(url: str) -> str | None:
    """Extract reading passage from mini-ielts.com."""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=30)
        resp.raise_for_status()
    except Exception as e:
        log.warning(f"Failed to fetch {url}: {e}")
        return None

    soup = BeautifulSoup(resp.text, 'lxml')

    # mini-ielts.com uses .passage-content or .reading-passage
    passage_div = soup.find('div', class_='passage-content') or \
                  soup.find('div', class_='reading-passage') or \
                  soup.find('div', class_='passage')

    if not passage_div:
        # Try article body
        passage_div = soup.find('article') or soup.find('div', class_='content')

    if not passage_div:
        return None

    # Remove question sections
    for tag in passage_div.find_all(['div', 'section'], class_=re.compile(r'question|answer|solution')):
        tag.decompose()

    text = passage_div.get_text('\n', strip=True)

    # Cutoff at question markers
    for pat in [r'Questions?\s+\d+', r'TRUE\s*/\s*FALSE', r'YES\s*/\s*NO', r'Answer']:
        m = re.search(pat, text, re.I)
        if m:
            text = text[:m.start()]

    return text.strip() if len(text.split()) >= 100 else None


def extract_generic(url: str) -> str | None:
    """Generic passage extraction for other IELTS sites."""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=30)
        resp.raise_for_status()
    except Exception as e:
        log.warning(f"Failed to fetch {url}: {e}")
        return None

    soup = BeautifulSoup(resp.text, 'lxml')

    # Remove scripts, styles, nav, footer, sidebar
    for tag in soup.find_all(['script', 'style', 'nav', 'footer', 'aside', 'header']):
        tag.decompose()

    # Try common article containers
    article = soup.find('article') or \
              soup.find('div', class_=re.compile(r'article|content|passage|post-content|entry-content')) or \
              soup.find('main')

    if not article:
        return None

    # Remove question/answer sections
    for tag in article.find_all(['div', 'section', 'ul', 'ol'],
                                 class_=re.compile(r'question|answer|solution|comment|sidebar|related|share')):
        tag.decompose()

    text = article.get_text('\n', strip=True)

    # Cutoff at question markers
    for pat in [r'Questions?\s+\d+\s*[-–]', r'TRUE\s*/\s*FALSE', r'YES\s*/\s*NO',
                r'Do the following statements', r'Choose the correct letter',
                r'Complete the (?:summary|sentences)', r'Answer(?:s)?\s*:']:
        m = re.search(pat, text, re.I)
        if m:
            text = text[:m.start()]

    # Clean up
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip() if len(text.split()) >= 100 else None


def get_domain(url: str) -> str:
    m = re.search(r'https?://(?:www\.)?([^/]+)', url)
    return m.group(1) if m else 'unknown'


def extract_passage(url: str, domain: str) -> str | None:
    """Route to the appropriate extractor."""
    if 'ielts-mentor.com' in domain:
        return extract_ieltsmentor(url)
    elif 'mini-ielts.com' in domain:
        return extract_miniielts(url)
    else:
        return extract_generic(url)


# ──────────────────────────────────────────────
# Main
# ──────────────────────────────────────────────

def main():
    dry_run = '--dry-run' in sys.argv
    domain_filter = None
    for i, arg in enumerate(sys.argv):
        if arg == '--domain' and i + 1 < len(sys.argv):
            domain_filter = sys.argv[i + 1]

    files = sorted(RECRAWL_DIR.glob('*.json'))
    if not files:
        print("No files to re-crawl.")
        return

    print(f"Re-crawling {len(files)} test files...")
    if dry_run:
        print("DRY RUN — no files will be modified")

    stats = {
        'total': 0,
        'success': 0,
        'still_short': 0,
        'fetch_failed': 0,
        'by_domain': {},
    }

    for i, f in enumerate(files):
        if not f.exists():
            continue
        data = json.loads(f.read_text(encoding='utf-8'))
        source_url = data.get('source_reference_url', '') or ''
        domain = get_domain(source_url)

        if domain_filter and domain_filter not in domain:
            continue

        stats['total'] += 1
        if i % 50 == 0:
            print(f"  [{i}/{len(files)}] Processing...")

        # Rate limiting — more conservative for ielts-mentor.com
        delay = 3.0 if 'ielts-mentor' in domain else 2.0
        time.sleep(delay)

        passage = extract_passage(source_url, domain)

        if passage is None:
            stats['fetch_failed'] += 1
            stats.setdefault('failed_urls', []).append(source_url)
            continue

        word_count = len(passage.split())

        if word_count >= MIN_PASSAGE_WORDS:
            stats['success'] += 1
            stats.setdefault('by_domain', {}).setdefault(domain, {'success': 0, 'fail': 0})
            stats['by_domain'][domain]['success'] += 1

            if not dry_run:
                # Update passageMd in the test file
                for exam in data.get('exams', []):
                    for section in exam.get('sections', []):
                        section['passageMd'] = passage

                # Move back to valid
                out_path = OUTPUT_DIR / f.name
                out_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
                f.unlink()
        else:
            stats['still_short'] += 1
            stats.setdefault('by_domain', {}).setdefault(domain, {'success': 0, 'fail': 0})
            stats['by_domain'][domain]['fail'] += 1

            if not dry_run:
                # Check if it's a GT Section 1 (legitimately short)
                is_gt = 'gt-reading' in source_url.lower() or 'general' in source_url.lower()
                if is_gt and word_count >= 150:
                    # GT Section 1 passages are legitimately 150-400 words
                    for exam in data.get('exams', []):
                        for section in exam.get('sections', []):
                            section['passageMd'] = passage
                    out_path = OUTPUT_DIR / f.name
                    out_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
                    f.unlink()
                    stats['success'] += 1
                    stats['still_short'] -= 1

    # Report
    report = {
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'total_processed': stats['total'],
        'success': stats['success'],
        'still_short': stats['still_short'],
        'fetch_failed': stats['fetch_failed'],
        'by_domain': stats.get('by_domain', {}),
    }
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')

    print()
    print("=== RE-CRAWL COMPLETE ===")
    print(f"Processed: {stats['total']}")
    print(f"Success (passage recovered): {stats['success']}")
    print(f"Still short: {stats['still_short']}")
    print(f"Fetch failed: {stats['fetch_failed']}")


if __name__ == '__main__':
    main()
