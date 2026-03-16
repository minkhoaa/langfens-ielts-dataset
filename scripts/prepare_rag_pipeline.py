#!/usr/bin/env python3
"""
prepare_rag_pipeline.py — Normalize + export all Phase 2 datasets for RAG + fine-tuning

Outputs:
  export/rag/writing_samples.jsonl       M1: Band 7+ essays → Qdrant writing_samples
  export/rag/grammar_knowledge.jsonl     M3: grammar pairs → Qdrant grammar_knowledge
  export/finetune/m1_writing.jsonl       M1: essay→feedback pairs (Gemini JSONL)
  export/finetune/m2_speaking.jsonl      M2: conv-turn pairs (Gemini JSONL)
  export/finetune/m3_grammar.jsonl       M3: error→corrected pairs (Gemini JSONL)

Usage:
  python3 scripts/prepare_rag_pipeline.py
  python3 scripts/prepare_rag_pipeline.py --force   # overwrite existing output
"""

import json
import logging
import argparse
from pathlib import Path
from tqdm import tqdm

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

ROOT = Path(__file__).parent.parent
ESSAYS_DIR = ROOT / "essays_clean"
GRAMMAR_DIR = ROOT / "grammar_pairs" / "processed"
SPEAKING_DIR = ROOT / "speaking_conversations" / "processed"
EXPORT_DIR = ROOT / "export"
RAG_DIR = EXPORT_DIR / "rag"
FINETUNE_DIR = EXPORT_DIR / "finetune"


def setup_dirs():
    RAG_DIR.mkdir(parents=True, exist_ok=True)
    FINETUNE_DIR.mkdir(parents=True, exist_ok=True)


def sanitize(text: str) -> str:
    """Strip control characters that break JSON single-line encoding."""
    return "".join(ch for ch in text if ch >= " " or ch in "\t\n")


def rag_line(doc_id: str, text: str, metadata: dict) -> str:
    return json.dumps({"id": doc_id, "text": sanitize(text), "metadata": metadata}, ensure_ascii=False)


def finetune_line(prompt: str, response: str) -> str:
    return json.dumps({
        "contents": [
            {"role": "user", "parts": [{"text": prompt}]},
            {"role": "model", "parts": [{"text": response}]},
        ]
    }, ensure_ascii=False)


# ─── M1: Writing ─────────────────────────────────────────────────────────────

def export_m1(force: bool):
    rag_path = RAG_DIR / "writing_samples.jsonl"
    ft_path = FINETUNE_DIR / "m1_writing.jsonl"

    if rag_path.exists() and ft_path.exists() and not force:
        log.info(f"  M1: files exist, skip (use --force to overwrite)")
        # Return stats from existing files
        rag_count = sum(1 for _ in rag_path.open())
        ft_count = sum(1 for _ in ft_path.open())
        return rag_count, ft_count

    log.info("  M1: Scanning essays_clean/ ...")
    files = list(ESSAYS_DIR.glob("*.json"))
    log.info(f"  M1: {len(files):,} total essay files")

    rag_count = 0
    ft_count = 0
    skipped_no_text = 0
    skipped_low_band = 0

    with rag_path.open("w", encoding="utf-8") as rag_f, \
         ft_path.open("w", encoding="utf-8") as ft_f:

        for fp in tqdm(files, desc="M1 essays", unit=" files"):
            try:
                doc = json.loads(fp.read_text(encoding="utf-8"))
            except Exception:
                continue

            essay_text = (doc.get("essay_text") or "").strip()
            topic = (doc.get("topic") or "").strip()
            band = doc.get("band_overall")
            doc_id = doc.get("id") or fp.stem

            if not essay_text or len(essay_text) < 50:
                skipped_no_text += 1
                continue

            # ── RAG: Band 7+ only ──────────────────────────────────────
            if band is not None and float(band) >= 7.0:
                rag_text = f"Topic: {topic}\n\n{essay_text}" if topic else essay_text
                metadata = {
                    "band_overall": float(band),
                    "task_type": doc.get("task_type") or "TASK_2",
                    "level": doc.get("level") or "B2",
                    "quality_tier": doc.get("quality_tier") or "band_only",
                    "word_count": doc.get("word_count") or len(essay_text.split()),
                    "source_url": doc.get("source_url") or "",
                }
                rag_f.write(rag_line(doc_id, rag_text, metadata) + "\n")
                rag_count += 1
            elif band is not None:
                skipped_low_band += 1

            # ── Fine-tuning: any band with criteria_feedback ───────────
            cf = doc.get("criteria_feedback") or {}
            qt = doc.get("quality_tier") or ""
            has_feedback = any(v for v in cf.values()) if cf else False

            if has_feedback and qt in ("complete", "scored"):
                task_type = doc.get("task_type") or "TASK_2"
                prompt = (
                    f"Analyze this IELTS {task_type} essay and provide band-level feedback:\n\n"
                    f"Topic: {topic}\n\n"
                    f"Essay:\n{essay_text}"
                )
                parts = []
                if band is not None:
                    parts.append(f"Overall Band: {band}")
                for key, label in [
                    ("task_response", "Task Response"),
                    ("coherence", "Coherence & Cohesion"),
                    ("lexical", "Lexical Resource"),
                    ("grammar", "Grammar Range & Accuracy"),
                ]:
                    val = (cf.get(key) or "").strip()
                    if val:
                        parts.append(f"{label}: {val}")

                if len(parts) >= 2:  # at least band + one criterion
                    response = "\n\n".join(parts)
                    ft_f.write(finetune_line(prompt, response) + "\n")
                    ft_count += 1

    log.info(f"  M1 RAG: {rag_count:,} docs (Band 7+), skipped low-band: {skipped_low_band:,}")
    log.info(f"  M1 Fine-tune: {ft_count:,} pairs")
    return rag_count, ft_count


# ─── M3: Grammar ─────────────────────────────────────────────────────────────

def export_m3(force: bool):
    rag_path = RAG_DIR / "grammar_knowledge.jsonl"
    ft_path = FINETUNE_DIR / "m3_grammar.jsonl"

    if rag_path.exists() and ft_path.exists() and not force:
        log.info("  M3: files exist, skip (use --force to overwrite)")
        return sum(1 for _ in rag_path.open()), sum(1 for _ in ft_path.open())

    log.info("  M3: Scanning grammar_pairs/processed/ ...")
    files = list(GRAMMAR_DIR.glob("*.json"))
    log.info(f"  M3: {len(files):,} grammar pair files")

    rag_count = 0
    ft_count = 0

    with rag_path.open("w", encoding="utf-8") as rag_f, \
         ft_path.open("w", encoding="utf-8") as ft_f:

        for fp in tqdm(files, desc="M3 grammar", unit=" files"):
            try:
                doc = json.loads(fp.read_text(encoding="utf-8"))
            except Exception:
                continue

            incorrect = (doc.get("incorrect") or "").strip()
            correct = (doc.get("correct") or "").strip()
            doc_id = doc.get("id") or fp.stem

            if not incorrect or not correct or incorrect.lower() == correct.lower():
                continue

            # ── RAG ────────────────────────────────────────────────────
            rag_text = f"Grammar Error Example:\nIncorrect: {incorrect}\nCorrected: {correct}"
            metadata = {
                "source_dataset": doc.get("source_dataset") or "",
                "task": doc.get("task") or "gec",
                "word_count": doc.get("word_count") or len(incorrect.split()),
            }
            rag_f.write(rag_line(doc_id, rag_text, metadata) + "\n")
            rag_count += 1

            # ── Fine-tuning ────────────────────────────────────────────
            prompt = f"Correct the grammar errors in this sentence:\n{incorrect}"
            response = correct
            ft_f.write(finetune_line(prompt, response) + "\n")
            ft_count += 1

    log.info(f"  M3 RAG: {rag_count:,} docs")
    log.info(f"  M3 Fine-tune: {ft_count:,} pairs")
    return rag_count, ft_count


# ─── M2: Speaking ────────────────────────────────────────────────────────────

def export_m2(force: bool):
    ft_path = FINETUNE_DIR / "m2_speaking.jsonl"

    if ft_path.exists() and not force:
        log.info("  M2: file exists, skip (use --force to overwrite)")
        return 0, sum(1 for _ in ft_path.open())

    log.info("  M2: Scanning speaking_conversations/processed/ ...")
    files = list(SPEAKING_DIR.glob("*.json"))
    log.info(f"  M2: {len(files):,} conversation files")

    ft_count = 0
    skipped = 0

    with ft_path.open("w", encoding="utf-8") as ft_f:
        for fp in tqdm(files, desc="M2 speaking", unit=" files"):
            try:
                doc = json.loads(fp.read_text(encoding="utf-8"))
            except Exception:
                continue

            turns = doc.get("turns") or []
            topic = doc.get("topic") or "general"
            ielts_part = doc.get("ielts_part") or "PART_1"

            if len(turns) < 4:
                skipped += 1
                continue

            # Sliding window: each examiner response is one training target
            # turns alternate: candidate, examiner, candidate, examiner...
            # We create a training example for each examiner response
            context_turns = []
            system_prefix = f"You are an IELTS examiner conducting a speaking test (topic: {topic}, {ielts_part}).\n\n"

            for i, turn in enumerate(turns):
                role = turn.get("role", "")
                text = (turn.get("text") or "").strip()
                if not text:
                    continue

                if role == "examiner" and len(context_turns) >= 1:
                    # Skip very short examiner responses (greetings, filler words)
                    if len(text) < 20:
                        context_turns.append(turn)
                        continue

                    # Build context string from previous turns
                    context_lines = []
                    for t in context_turns:
                        r = t.get("role", "")
                        tx = (t.get("text") or "").strip()
                        label = "Candidate" if r == "candidate" else "Examiner"
                        context_lines.append(f"{label}: {tx}")

                    # The last context entry should be a candidate turn
                    if context_turns[-1].get("role") == "candidate":
                        conversation_so_far = "\n".join(context_lines)
                        prompt = f"{system_prefix}Conversation so far:\n{conversation_so_far}\n\nRespond as the IELTS examiner:"
                        response = text
                        ft_f.write(finetune_line(prompt, response) + "\n")
                        ft_count += 1

                context_turns.append(turn)

    log.info(f"  M2 Fine-tune: {ft_count:,} pairs (from {len(files):,} conversations)")
    return 0, ft_count


# ─── Main ─────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Prepare RAG + fine-tuning data export")
    parser.add_argument("--force", action="store_true", help="Overwrite existing output files")
    args = parser.parse_args()

    log.info("=" * 60)
    log.info("Langfens Phase 2 — RAG & Fine-tuning Export Pipeline")
    log.info("=" * 60)

    setup_dirs()

    # ── M1 Writing ──────────────────────────────────────────────────────
    log.info("[M1] Writing Comparative Examiner ...")
    m1_rag, m1_ft = export_m1(args.force)

    # ── M3 Grammar ──────────────────────────────────────────────────────
    log.info("[M3] Grammar Deep Error Explainer ...")
    m3_rag, m3_ft = export_m3(args.force)

    # ── M2 Speaking ─────────────────────────────────────────────────────
    log.info("[M2] Speaking Roleplay Agent ...")
    _, m2_ft = export_m2(args.force)

    # ── Summary ─────────────────────────────────────────────────────────
    log.info("=" * 60)
    log.info("EXPORT COMPLETE")
    log.info("=" * 60)
    log.info(f"  RAG files (→ Qdrant):")
    log.info(f"    writing_samples.jsonl   : {m1_rag:>8,} docs")
    log.info(f"    grammar_knowledge.jsonl : {m3_rag:>8,} docs")
    log.info(f"  Fine-tuning files (→ Gemini):")
    log.info(f"    m1_writing.jsonl        : {m1_ft:>8,} pairs")
    log.info(f"    m2_speaking.jsonl       : {m2_ft:>8,} pairs")
    log.info(f"    m3_grammar.jsonl        : {m3_ft:>8,} pairs")
    log.info(f"")
    log.info(f"  Output directory: {EXPORT_DIR}")
    log.info("=" * 60)
    log.info("Next steps:")
    log.info("  1. Start Qdrant: docker run -p 6333:6333 qdrant/qdrant")
    log.info("  2. Embed + upload RAG files: python3 scripts/embed_and_upload.py")
    log.info("  3. Upload finetune/*.jsonl to Google AI Studio for fine-tuning")


if __name__ == "__main__":
    main()
