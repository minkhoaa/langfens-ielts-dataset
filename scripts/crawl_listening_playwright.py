#!/usr/bin/env python3
"""
crawl_listening_playwright.py — Crawl IELTS Listening tests from mini-ielts.com
Uses Playwright (headless Chromium) to handle JS-rendered pages.

mini-ielts.com page structure (view-solution URL):
  - Answer Table: "1. picture  4. bank logo  2. magnetic strip ..."
  - Transcript: "A debit card\nOf course, one of the things..."

Output: tests/raw_listening/*.json  (LANGFENS schema, status=DRAFT)
"""

import json
import re
import time
import uuid
import logging
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

NEEDS_RECRAWL_DIR = Path(__file__).parent.parent / "tests_needs_recrawl"
OUT_DIR = Path(__file__).parent.parent / "tests" / "raw_listening"
OUT_DIR.mkdir(parents=True, exist_ok=True)

DELAY = 2.0  # seconds between requests


def slugify(text: str) -> str:
    text = re.sub(r"[^\w\s-]", "", text.lower())
    return re.sub(r"[\s_-]+", "-", text).strip("-")[:60]


def save_test(test_doc: dict, slug: str) -> bool:
    fp = OUT_DIR / f"{slug}.json"
    if fp.exists():
        log.info(f"  skip (exists): {fp.name}")
        return False
    with open(fp, "w", encoding="utf-8") as f:
        json.dump(test_doc, f, indent=2, ensure_ascii=False)
    log.info(f"  saved: {fp.name}")
    return True


def get_listening_urls_from_needs_recrawl() -> list[str]:
    """Extract mini-ielts listening URLs from tests_needs_recrawl/ — prefer view-solution."""
    urls = {}  # test_id → best_url
    for f in NEEDS_RECRAWL_DIR.glob("*.json"):
        try:
            d = json.loads(f.read_text())
            url = d.get("source_reference_url", "")
            if "mini-ielts.com" not in url or "listen" not in url.lower():
                continue
            # Extract test ID
            m = re.search(r"/(\d+)/", url)
            if not m:
                continue
            test_id = m.group(1)
            # Prefer view-solution URL
            if test_id not in urls or "view-solution" in url:
                urls[test_id] = url
        except Exception:
            pass
    # Convert non-view-solution URLs
    result = []
    for test_id, url in sorted(urls.items()):
        if "/view-solution/listening/" not in url:
            m = re.match(r"https://mini-ielts\.com/(\d+)/listening/(.+)", url)
            if m:
                url = f"https://mini-ielts.com/{m.group(1)}/view-solution/listening/{m.group(2)}"
        result.append(url)
    log.info(f"Found {len(result)} unique mini-ielts listening tests from tests_needs_recrawl/")
    return result


def parse_answer_table(body_text: str) -> dict[int, str]:
    """Parse the 'Answer Table' section: '1. picture  4. bank logo  2. 8  ...'"""
    answers = {}
    # Find the Answer Table section
    match = re.search(r"Answer Table\s*\n(.*?)(?:\n\n|\nFound a mistake|$)", body_text, re.DOTALL)
    if not match:
        return answers
    table_text = match.group(1)
    # Parse entries like "1. picture" or "1. 8" or "1	picture" (tab-separated)
    # Allow any character in answer including digits (for number answers like "8", "86")
    for entry in re.finditer(r"(\d+)[.\s\t]+(.+?)(?=\s*\d+[.\s\t]|\s*$|\n)", table_text):
        num = int(entry.group(1))
        answer = entry.group(2).strip().rstrip(".\t")
        # Remove trailing whitespace and tab characters
        answer = re.sub(r"\s+$", "", answer)
        if answer and len(answer) <= 60:
            answers[num] = answer
    return answers


def parse_mini_ielts_view_solution(page, url: str) -> dict | None:
    """Parse mini-ielts.com view-solution listening page."""
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        time.sleep(2)

        body_text = page.inner_text("body")
        if not body_text or len(body_text) < 100:
            return None

        # Title
        title_match = re.search(r"Solution for:\s*(.+?)[\n\r]", body_text)
        title = title_match.group(1).strip() if title_match else ""
        if not title:
            m = re.search(r"/listening/([^/\n]+)", url)
            title = m.group(1).replace("-", " ").title() if m else "IELTS Listening Test"

        # Answers from Answer Table
        answers = parse_answer_table(body_text)
        log.info(f"  Found {len(answers)} answers")

        # Transcript — everything after the test title heading
        transcript = ""
        exam_review_match = re.search(r"Exam Review\s*\n(.+?)(?:\nOther Tests|\Z)", body_text, re.DOTALL)
        if exam_review_match:
            transcript_raw = exam_review_match.group(1).strip()
            # Remove the title from transcript if it's at the start
            if transcript_raw.startswith(title):
                transcript_raw = transcript_raw[len(title):].strip()
            transcript = transcript_raw

        if not transcript:
            # Fallback: large paragraph after "Answer"
            parts = body_text.split("chip\n" if "chip" in body_text else "\n\n")
            if len(parts) > 1:
                transcript = parts[-1].strip()[:3000]

        # Build questions from answer table
        if answers:
            # Find question instruction from test page
            q_type = "NOTE_COMPLETION"
            q_instruction = "Complete the notes/diagram. Write ONE OR TWO WORDS for each answer."

            questions = []
            for num in sorted(answers.keys()):
                answer = answers[num]
                q_doc = {
                    "id": str(uuid.uuid4()),
                    "idx": num,
                    "type": q_type,
                    "skill": "LISTENING",
                    "difficulty": 5,
                    "promptMd": f"Question {num}: Write ONE OR TWO WORDS. ___",
                    "explanationMd": None,
                    "options": [],
                    "blankAcceptTexts": {"blank_1": [answer.lower(), answer.lower().rstrip("s")]},
                    "blankAcceptRegex": {},
                    "matchPairs": {},
                    "orderCorrects": [],
                    "shortAnswerAcceptTexts": [],
                    "shortAnswerAcceptRegex": [],
                }
                questions.append(q_doc)
        else:
            # No answers found — try to detect questions from page
            log.warning(f"  No answer table found for: {url}")
            return None

        slug = slugify(title)
        return {
            "schemaVersion": "1.0.0",
            "source_reference_url": url,
            "exams": [{
                "id": str(uuid.uuid4()),
                "slug": slug,
                "title": f"IELTS Listening: {title}",
                "descriptionMd": None,
                "category": "IELTS",
                "level": "B2",
                "status": "DRAFT",
                "durationMin": 30,
                "sections": [{
                    "id": str(uuid.uuid4()),
                    "idx": 1,
                    "title": "Section 1",
                    "passageMd": transcript[:5000] if transcript else None,
                    "instructionsMd": "Listen to the audio and answer the questions. Write ONE OR TWO WORDS.",
                    "audioUrl": None,
                    "transcriptMd": transcript[:5000] if transcript else None,
                    "questions": questions,
                }],
            }],
        }

    except Exception as e:
        log.warning(f"  Failed to parse {url}: {e}")
        return None


def get_more_mini_ielts_urls(page) -> list[str]:
    """Crawl mini-ielts listening index for additional URLs."""
    urls = []
    try:
        idx_url = "https://mini-ielts.com/ielts-listening-practice-tests"
        page.goto(idx_url, wait_until="domcontentloaded", timeout=20000)
        time.sleep(2)
        body = page.inner_text("body")

        # Extract test IDs from page links
        links = page.query_selector_all("a[href*='/listening/'], a[href*='listening']")
        for link in links:
            href = link.get_attribute("href") or ""
            if href.startswith("/"):
                href = "https://mini-ielts.com" + href
            if "mini-ielts.com" in href and "/listening/" in href:
                # Convert to view-solution
                m = re.match(r"https://mini-ielts\.com/(\d+)/listening/(.+)", href)
                if m:
                    href = f"https://mini-ielts.com/{m.group(1)}/view-solution/listening/{m.group(2)}"
                if href not in urls:
                    urls.append(href)

        log.info(f"mini-ielts index: found {len(urls)} listening URLs")
    except Exception as e:
        log.warning(f"Failed to crawl mini-ielts index: {e}")
    return urls


def main():
    log.info("=" * 60)
    log.info("Phase D2: Crawling IELTS Listening Tests (Playwright)")
    log.info("=" * 60)

    # Collect URLs from needs_recrawl
    urls = get_listening_urls_from_needs_recrawl()

    from playwright.sync_api import sync_playwright

    saved_total = 0
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        ctx = browser.new_context(
            user_agent="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36",
            viewport={"width": 1280, "height": 800},
        )
        page = ctx.new_page()

        # Try index page for additional URLs
        index_urls = get_more_mini_ielts_urls(page)
        known_ids = {re.search(r"/(\d+)/", u).group(1) for u in urls if re.search(r"/(\d+)/", u)}
        for u in index_urls:
            m = re.search(r"/(\d+)/", u)
            if m and m.group(1) not in known_ids:
                urls.append(u)
                known_ids.add(m.group(1))

        log.info(f"Total URLs to process: {len(urls)}")

        for i, url in enumerate(urls):
            log.info(f"[{i+1}/{len(urls)}] {url[:80]}")
            doc = parse_mini_ielts_view_solution(page, url)
            if doc:
                title = doc["exams"][0]["title"]
                slug = f"mini-ielts-{slugify(title)}"
                if save_test(doc, slug):
                    saved_total += 1
            time.sleep(DELAY)

        browser.close()

    log.info("=" * 60)
    files_saved = list(OUT_DIR.glob("*.json"))
    log.info(f"Listening tests saved this run: {saved_total}")
    log.info(f"Total in output dir: {len(files_saved)}")
    log.info(f"Output: {OUT_DIR}")


if __name__ == "__main__":
    main()
