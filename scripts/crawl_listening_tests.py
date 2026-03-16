#!/usr/bin/env python3
"""
crawl_listening_tests.py — Crawl IELTS Listening tests from public sources
Sources:
  - mini-ielts.com (Listening sections)
  - ieltsmentor.com (Listening practice tests)

Output: tests/raw_listening/*.json  (LANGFENS schema, status=DRAFT)
Then run: python3 schema/validate_import.py tests/raw_listening/ to validate
"""

import json
import re
import time
import uuid
import logging
from pathlib import Path

import requests
from bs4 import BeautifulSoup

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

OUT_DIR = Path(__file__).parent.parent / "tests" / "raw_listening"
OUT_DIR.mkdir(parents=True, exist_ok=True)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}
DELAY = 1.5  # seconds between requests


# ─── Helpers ─────────────────────────────────────────────────────────────────

def slugify(text: str) -> str:
    text = re.sub(r"[^\w\s-]", "", text.lower())
    return re.sub(r"[\s_-]+", "-", text).strip("-")[:60]


def save_test(test_doc: dict, slug: str):
    fp = OUT_DIR / f"{slug}.json"
    if fp.exists():
        log.info(f"  skip (exists): {fp.name}")
        return False
    with open(fp, "w", encoding="utf-8") as f:
        json.dump(test_doc, f, indent=2, ensure_ascii=False)
    log.info(f"  saved: {fp.name}")
    return True


# ─── mini-ielts.com Listening ─────────────────────────────────────────────────

MINI_IELTS_LISTENING_URLS = [
    "https://mini-ielts.com/{id}/view-solution/listening/{slug}"
]

def get_mini_ielts_listening_list() -> list[str]:
    """Fetch list of Listening test URLs from mini-ielts.com index."""
    urls = []
    index_url = "https://mini-ielts.com/ielts-listening-practice-tests"
    try:
        resp = requests.get(index_url, headers=HEADERS, timeout=15)
        soup = BeautifulSoup(resp.text, "html.parser")

        # Find links to listening tests
        for a in soup.select("a[href*='/listening/']"):
            href = a.get("href", "")
            if href and "mini-ielts.com" not in href:
                href = "https://mini-ielts.com" + href
            if "/listening/" in href and href not in urls:
                urls.append(href)

        log.info(f"mini-ielts: found {len(urls)} listening URLs from index")
    except Exception as e:
        log.warning(f"Failed to fetch mini-ielts index: {e}")

    # Fallback: known listening test IDs (from audit — mini-ielts.com/988 is listening)
    # Try IDs 900-1000 pattern
    if not urls:
        log.info("mini-ielts: using fallback ID range")
        for test_id in range(900, 950):
            urls.append(f"https://mini-ielts.com/{test_id}/view-solution/listening/test-{test_id}")

    return urls[:30]  # Limit to 30 URLs


def parse_mini_ielts_listening(url: str) -> dict | None:
    """Parse a mini-ielts.com listening test page."""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        if resp.status_code != 200:
            return None
        soup = BeautifulSoup(resp.text, "html.parser")

        # Title
        title_el = soup.select_one("h1.test-title, h1, .content-title h1")
        title = title_el.get_text(strip=True) if title_el else "IELTS Listening Test"

        # Transcript/passage
        transcript_el = soup.select_one(".transcript, .audio-transcript, #transcript")
        transcript = ""
        if transcript_el:
            transcript = transcript_el.get_text("\n", strip=True)

        # Audio URL
        audio_el = soup.select_one("audio source, audio[src]")
        audio_url = None
        if audio_el:
            audio_url = audio_el.get("src", "")

        # Questions
        questions = []
        q_containers = soup.select(".question-item, .question, li.question")

        for q_el in q_containers:
            q_text = q_el.get_text(" ", strip=True)
            if not q_text or len(q_text) < 5:
                continue

            # Detect question type
            if "___" in q_text or "______" in q_text:
                q_type = "NOTE_COMPLETION"
            elif any(x in q_text.lower() for x in ["true", "false", "not given"]):
                q_type = "TRUE_FALSE_NOT_GIVEN"
            else:
                q_type = "MULTIPLE_CHOICE_SINGLE"

            # Find options
            options = []
            for opt_el in q_el.select("li, .option, input[type=radio]"):
                opt_text = opt_el.get_text(strip=True)
                if opt_text and len(opt_text) > 1:
                    options.append({
                        "id": str(uuid.uuid4()),
                        "idx": len(options) + 1,
                        "contentMd": opt_text,
                        "isCorrect": False,
                    })

            q_doc = {
                "id": str(uuid.uuid4()),
                "idx": len(questions) + 1,
                "type": q_type,
                "skill": "LISTENING",
                "difficulty": 5,
                "promptMd": q_text,
                "explanationMd": None,
                "options": options if options else [],
                "blankAcceptTexts": {},
                "blankAcceptRegex": {},
                "matchPairs": {},
                "orderCorrects": [],
                "shortAnswerAcceptTexts": [],
                "shortAnswerAcceptRegex": [],
            }
            questions.append(q_doc)

        if not questions:
            return None

        slug = slugify(title)
        test_doc = {
            "schemaVersion": "1.0.0",
            "source_reference_url": url,
            "exams": [{
                "id": str(uuid.uuid4()),
                "slug": slug,
                "title": title,
                "descriptionMd": None,
                "category": "IELTS",
                "level": "B2",
                "status": "DRAFT",
                "durationMin": 30,
                "sections": [{
                    "id": str(uuid.uuid4()),
                    "idx": 1,
                    "title": "Section 1",
                    "passageMd": transcript or None,
                    "instructionsMd": "Listen to the audio and answer the questions.",
                    "audioUrl": audio_url,
                    "transcriptMd": transcript if transcript else None,
                    "questions": questions,
                }],
            }],
        }
        return test_doc

    except Exception as e:
        log.warning(f"Failed to parse {url}: {e}")
        return None


# ─── ieltsmentor.com Listening ────────────────────────────────────────────────

def get_ieltsmentor_listening_urls() -> list[str]:
    """Fetch listening test URLs from ieltsmentor.com."""
    urls = []
    try:
        index_url = "https://ieltsmentor.com/ielts-listening-practice-test/"
        resp = requests.get(index_url, headers=HEADERS, timeout=15)
        soup = BeautifulSoup(resp.text, "html.parser")

        for a in soup.select("a[href*='listening']"):
            href = a.get("href", "")
            if not href.startswith("http"):
                href = "https://ieltsmentor.com" + href
            if "listening" in href.lower() and href not in urls:
                urls.append(href)

        log.info(f"ieltsmentor: found {len(urls)} listening URLs")
    except Exception as e:
        log.warning(f"Failed to fetch ieltsmentor listening list: {e}")

    return urls[:20]


def parse_ieltsmentor_listening(url: str) -> dict | None:
    """Parse ieltsmentor.com listening test."""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        if resp.status_code != 200:
            return None
        soup = BeautifulSoup(resp.text, "html.parser")

        title_el = soup.select_one("h1, .entry-title")
        title = title_el.get_text(strip=True) if title_el else "IELTS Listening"
        if not any(kw in title.lower() for kw in ["listen", "ielts"]):
            return None

        # Passage/transcript
        content_el = soup.select_one(".entry-content, article .content, main")
        transcript = ""
        if content_el:
            paragraphs = [p.get_text(strip=True) for p in content_el.select("p") if p.get_text(strip=True)]
            transcript = "\n\n".join(paragraphs[:10])

        # Questions from tables or lists
        questions = []
        for i, q_el in enumerate(soup.select("table tr, .question")):
            q_text = q_el.get_text(" ", strip=True)
            if len(q_text) < 10:
                continue

            q_type = "SHORT_ANSWER"
            if "____" in q_text:
                q_type = "NOTE_COMPLETION"
            elif any(x in q_text.upper() for x in ["TRUE", "FALSE", "NOT GIVEN"]):
                q_type = "TRUE_FALSE_NOT_GIVEN"

            questions.append({
                "id": str(uuid.uuid4()),
                "idx": i + 1,
                "type": q_type,
                "skill": "LISTENING",
                "difficulty": 5,
                "promptMd": q_text,
                "explanationMd": None,
                "options": [],
                "blankAcceptTexts": {},
                "blankAcceptRegex": {},
                "matchPairs": {},
                "orderCorrects": [],
                "shortAnswerAcceptTexts": [],
                "shortAnswerAcceptRegex": [],
            })
            if len(questions) >= 10:
                break

        if not questions:
            return None

        slug = slugify(title)
        return {
            "schemaVersion": "1.0.0",
            "source_reference_url": url,
            "exams": [{
                "id": str(uuid.uuid4()),
                "slug": slug,
                "title": title,
                "descriptionMd": None,
                "category": "IELTS",
                "level": "B2",
                "status": "DRAFT",
                "durationMin": 30,
                "sections": [{
                    "id": str(uuid.uuid4()),
                    "idx": 1,
                    "title": "Listening Section 1",
                    "passageMd": transcript if transcript else None,
                    "instructionsMd": "Answer the questions based on what you hear.",
                    "audioUrl": None,
                    "transcriptMd": transcript if transcript else None,
                    "questions": questions,
                }],
            }],
        }

    except Exception as e:
        log.warning(f"Failed to parse {url}: {e}")
        return None


# ─── Main ─────────────────────────────────────────────────────────────────────

def main():
    log.info("=" * 60)
    log.info("Phase D2: Crawling IELTS Listening Tests")
    log.info("=" * 60)

    saved_total = 0

    # Source 1: mini-ielts.com
    log.info("[D2a] mini-ielts.com listening tests...")
    mini_urls = get_mini_ielts_listening_list()
    for url in mini_urls:
        log.info(f"  Fetching: {url[:70]}")
        doc = parse_mini_ielts_listening(url)
        if doc:
            slug = f"mini-ielts-{slugify(doc['exams'][0]['title'])}"
            if save_test(doc, slug):
                saved_total += 1
        time.sleep(DELAY)

    # Source 2: ieltsmentor.com
    log.info("[D2b] ieltsmentor.com listening tests...")
    mentor_urls = get_ieltsmentor_listening_urls()
    for url in mentor_urls:
        log.info(f"  Fetching: {url[:70]}")
        doc = parse_ieltsmentor_listening(url)
        if doc:
            slug = f"mentor-{slugify(doc['exams'][0]['title'])}"
            if save_test(doc, slug):
                saved_total += 1
        time.sleep(DELAY)

    log.info("=" * 60)
    files_saved = list(OUT_DIR.glob("*.json"))
    log.info(f"Listening tests saved: {len(files_saved)}")
    log.info(f"Output: {OUT_DIR}")

    if files_saved:
        log.info("Next: validate with python3 schema/validate_import.py tests/raw_listening/")
    else:
        log.warning("No listening tests saved — sources may have changed structure")


if __name__ == "__main__":
    main()
