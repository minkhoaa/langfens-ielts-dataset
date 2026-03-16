#!/usr/bin/env python3
"""
download_hf_grammar.py — Download grammar error/correction datasets from HuggingFace
Target: 2,000+ sentence-level pairs for M3 Grammar Explainer fine-tuning

Sources:
- grammarly/coedit (primary): 69k grammar edits with type labels
- jfleg: JFLEG fluency correction dataset ~1.5k
- Fallback: search other GEC datasets
"""

import json
import uuid
import os
from pathlib import Path
from tqdm import tqdm

OUTPUT_DIR = Path(__file__).parent.parent / "grammar_pairs" / "raw"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

TARGET_PAIRS = 5000  # Download more than needed, process later


def download_coedit():
    """
    grammarly/coedit: 69k examples of sentence edits categorized by type.
    Columns: task, src, tgt
    task values: grammar, fluency, clarity, coherence, paraphrase, simplification
    """
    from datasets import load_dataset

    print("[B1] Downloading grammarly/coedit ...")
    out_dir = OUTPUT_DIR / "coedit"
    out_dir.mkdir(exist_ok=True)

    # Task values: 'gec', 'fluency', 'clarity', 'coherence', 'paraphrase', 'simplification'
    # src has instruction embedded: "Remove all grammatical errors from this text: {sentence}"
    def strip_instruction(text):
        if ": " in text[:120]:
            return text.split(": ", 1)[1].strip()
        return text

    try:
        ds = load_dataset("grammarly/coedit", split="train", streaming=True)
        saved = 0
        errors = 0

        with tqdm(desc="coedit", unit=" pairs") as pbar:
            for item in ds:
                task = item.get("task", "")
                raw_src = item.get("src", "").strip()
                tgt = item.get("tgt", "").strip()

                # Only gec (grammar) and fluency tasks
                if task not in {"gec", "fluency"}:
                    continue

                # Strip instruction prefix from src
                src = strip_instruction(raw_src)

                # Skip if identical (no actual correction)
                if src == tgt:
                    continue

                # Filter sentence length: 10-80 words (IELTS-appropriate)
                word_count = len(src.split())
                if word_count < 10 or word_count > 80:
                    continue

                doc = {
                    "id": str(uuid.uuid4()),
                    "source_dataset": "grammarly/coedit",
                    "task": task,
                    "incorrect": src,
                    "correct": tgt,
                    "word_count": word_count,
                }

                fp = out_dir / f"pair_{saved:06d}.json"
                with open(fp, "w", encoding="utf-8") as f:
                    json.dump(doc, f, ensure_ascii=False)

                saved += 1
                pbar.update(1)

                if saved >= TARGET_PAIRS:
                    break

        print(f"  ✅ coedit: {saved:,} pairs saved to {out_dir}")
        return saved

    except Exception as e:
        print(f"  ❌ coedit failed: {e}")
        return 0


def download_jfleg():
    """
    jfleg: JFLEG fluency correction dataset.
    Columns: sentence, corrections (list of corrections)
    """
    from datasets import load_dataset

    print("[B2] Downloading jfleg ...")
    out_dir = OUTPUT_DIR / "jfleg"
    out_dir.mkdir(exist_ok=True)

    try:
        ds = load_dataset("jfleg", split="validation", streaming=True)
        saved = 0

        with tqdm(desc="jfleg", unit=" pairs") as pbar:
            for item in ds:
                src = item.get("sentence", "").strip()
                corrections = item.get("corrections", [])

                if not src or not corrections:
                    continue

                # Use first non-empty correction
                tgt = next((c.strip() for c in corrections if c and c.strip() != src), None)
                if not tgt:
                    continue

                word_count = len(src.split())
                if word_count < 8 or word_count > 80:
                    continue

                doc = {
                    "id": str(uuid.uuid4()),
                    "source_dataset": "jfleg",
                    "task": "fluency",
                    "incorrect": src,
                    "correct": tgt,
                    "word_count": word_count,
                    "all_corrections": [c for c in corrections if c],
                }

                fp = out_dir / f"pair_{saved:06d}.json"
                with open(fp, "w", encoding="utf-8") as f:
                    json.dump(doc, f, ensure_ascii=False)

                saved += 1
                pbar.update(1)

        print(f"  ✅ jfleg: {saved:,} pairs saved to {out_dir}")
        return saved

    except Exception as e:
        print(f"  ❌ jfleg failed: {e}")
        return 0


def download_wi_locness():
    """
    wi_locness: BEA-2019 Write & Improve + LOCNESS dataset.
    Grammar error correction with detailed annotations.
    """
    from datasets import load_dataset

    print("[B3] Downloading wi_locness ...")
    out_dir = OUTPUT_DIR / "wi_locness"
    out_dir.mkdir(exist_ok=True)

    try:
        ds = load_dataset("wi_locness", "wi", split="train", streaming=True)
        saved = 0

        with tqdm(desc="wi_locness", unit=" pairs") as pbar:
            for item in ds:
                # wi_locness has 'text' and 'edits' fields
                text = item.get("text", "").strip()
                edits = item.get("edits", []) or []

                if not text or not edits:
                    continue

                # Build corrected text from edits (simplified: use first edit set)
                # Format: each edit has orig_str, cor_str
                corrected = text
                for edit_set in edits[:1]:  # first annotator
                    for edit in (edit_set or []):
                        if isinstance(edit, dict):
                            orig = edit.get("orig_str", "")
                            cor = edit.get("cor_str", "")
                            if orig != cor and orig:
                                corrected = corrected.replace(orig, cor, 1)

                if corrected == text:
                    continue  # No correction

                word_count = len(text.split())
                if word_count < 8 or word_count > 150:
                    continue

                doc = {
                    "id": str(uuid.uuid4()),
                    "source_dataset": "wi_locness",
                    "task": "grammar",
                    "incorrect": text,
                    "correct": corrected,
                    "word_count": word_count,
                }

                fp = out_dir / f"pair_{saved:06d}.json"
                with open(fp, "w", encoding="utf-8") as f:
                    json.dump(doc, f, ensure_ascii=False)

                saved += 1
                pbar.update(1)

                if saved >= 2000:
                    break

        print(f"  ✅ wi_locness: {saved:,} pairs saved to {out_dir}")
        return saved

    except Exception as e:
        print(f"  ❌ wi_locness failed: {e}")
        return 0


def main():
    print("=" * 60)
    print("Phase B: Downloading Grammar Correction Datasets")
    print("=" * 60)
    print(f"Output: {OUTPUT_DIR}")
    print()

    total = 0
    total += download_coedit()
    total += download_jfleg()
    total += download_wi_locness()

    print()
    print("=" * 60)
    print(f"TOTAL grammar pairs downloaded: {total:,}")
    subdirs = list(OUTPUT_DIR.iterdir())
    for d in subdirs:
        n = len(list(d.glob("*.json")))
        print(f"  {d.name}: {n:,} files")
    print()
    print("Next: run process_grammar_pairs.py")


if __name__ == "__main__":
    main()
