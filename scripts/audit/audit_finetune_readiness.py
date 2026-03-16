#!/usr/bin/env python3
"""
audit_finetune_readiness.py — Đánh giá data sẵn sàng cho fine-tuning Gemini 2.5 Flash Lite
Kiểm tra từng module M1/M2/M3 — có đủ training examples không?

Gemini fine-tuning JSONL format:
{"contents": [{"role": "user", "parts": [{"text": "..."}]}, {"role": "model", "parts": [{"text": "..."}]}]}
"""

import json
from pathlib import Path
from collections import Counter

ESSAYS_DIR = Path(__file__).parents[2] / "essays_clean"
ESSAYS_NO_SRC_DIR = Path(__file__).parents[2] / "essays_no_source"
HF_DIR = Path(__file__).parents[2] / "hf_datasets"
GRAMMAR_PROCESSED_DIR = Path(__file__).parents[2] / "grammar_pairs" / "processed"
SPEAKING_PROCESSED_DIR = Path(__file__).parents[2] / "speaking_conversations" / "processed"
OUTPUT_FILE = Path(__file__).parent / "output" / "finetune_readiness.json"

# Targets per module
M1_TARGET = 500   # Writing Comparative: essay → comparative analysis
M2_TARGET = 500   # Speaking Roleplay: conversation history → response
M3_TARGET = 300   # Grammar Explainer: error sentence → theory + explanation


# ─── M1: Writing Comparative ─────────────────────────────────────────────────

def check_m1_writing():
    """
    Source: essays_clean + j-hyeok HF dataset
    Need: Band 7-9 essays with scored quality_tier + criteria_feedback
    These become: essay_text → comparative_analysis (pair)
    """
    print("  [M1] Scanning essays_clean for Band 7+ scored essays...")

    band_7_scored = 0
    band_7_with_feedback = 0
    sampled = []

    files = list(ESSAYS_DIR.glob("*.json"))
    for fp in files:
        try:
            with open(fp, encoding="utf-8") as f:
                doc = json.load(f)
        except Exception:
            continue

        band = doc.get("band_overall")
        qt = doc.get("quality_tier", "")
        cf = doc.get("criteria_feedback", {}) or {}

        if band is not None and float(band) >= 7.0 and qt == "scored":
            band_7_scored += 1
            if any(v for v in cf.values()):
                band_7_with_feedback += 1
                if len(sampled) < 3:
                    sampled.append({
                        "band": band,
                        "task_type": doc.get("task_type"),
                        "word_count": doc.get("word_count"),
                        "feedback_keys": [k for k, v in cf.items() if v],
                    })

    # Also count j-hyeok HF dataset (has band scores)
    jhyeok_dir = HF_DIR / "j-hyeok__CLEAN-IELTS-writing-task-2-evaluation"
    jhyeok_band7 = 0
    if jhyeok_dir.exists():
        for fp in jhyeok_dir.glob("*.json"):
            try:
                with open(fp, encoding="utf-8") as f:
                    doc = json.load(f)
                band = doc.get("content", {}).get("bandScore")
                if band is not None and float(band) >= 7.0:
                    jhyeok_band7 += 1
            except Exception:
                continue

    total_m1 = band_7_with_feedback + jhyeok_band7
    status = "READY" if total_m1 >= M1_TARGET else "NOT READY"

    return {
        "essays_clean_band7_scored": band_7_scored,
        "essays_clean_band7_with_feedback": band_7_with_feedback,
        "jhyeok_band7_essays": jhyeok_band7,
        "total_usable_pairs": total_m1,
        "target": M1_TARGET,
        "status": status,
        "note": (
            "essays_clean has text+band+feedback. j-hyeok has text+band (no structured feedback). "
            "Training approach: use high-band essays as 'model' output examples paired with lower-band as 'user' input. "
            "Or: use criteria_feedback as ground truth for comparative analysis."
        ),
        "sample_entries": sampled,
    }


# ─── M2: Speaking Roleplay ────────────────────────────────────────────────────

def check_m2_speaking():
    """
    Source: qwertyuiopasdfg (216), Steven__coherence (1615), Steven__answer (216)
    + speaking_conversations/processed/ (multi-turn from HF ultrachat_200k)
    Need: conversation pairs (Q → A) for roleplay training
    """
    print("  [M2] Scanning speaking HF datasets...")

    speaking_datasets = [
        "qwertyuiopasdfg__IELTs-Speaking-answer",
        "Steven111223__IELTs-Speaking-answer",
        "Steven111223__coherence-speaking-part2-ielts",
        "felixnatanaelbutarbutar__coherence-ielts-part1-part2",
        "felixnatanaelbutarbutar__part2-ielts-coherence",
    ]

    dataset_counts = {}
    total_qa_pairs = 0
    multi_turn_count = 0
    negative_band_count = 0
    sampled = []

    for ds_name in speaking_datasets:
        ds_dir = HF_DIR / ds_name
        if not ds_dir.exists():
            dataset_counts[ds_name] = {"files": 0, "exists": False}
            continue

        files = list(ds_dir.glob("*.json"))
        qa_pairs = 0
        negative_band = 0

        for fp in files:
            try:
                with open(fp, encoding="utf-8") as f:
                    doc = json.load(f)
                content = doc.get("content", {}) or {}
                prompt = content.get("prompt", "")
                answer = content.get("sampleAnswer", "")
                band = content.get("bandScore")

                if prompt and answer:
                    qa_pairs += 1
                    if len(sampled) < 2:
                        sampled.append({
                            "dataset": ds_name,
                            "prompt": prompt[:80],
                            "answer_length": len(answer),
                            "bandScore": band,
                        })
                if band is not None and float(band) < 0:
                    negative_band += 1
            except Exception:
                continue

        dataset_counts[ds_name] = {
            "files": len(files),
            "qa_pairs": qa_pairs,
            "negative_band_count": negative_band,
            "exists": True,
        }
        total_qa_pairs += qa_pairs
        negative_band_count += negative_band

    # Multi-turn check: look for any dataset with conversation structure
    for ds_dir in HF_DIR.iterdir():
        if not ds_dir.is_dir():
            continue
        sample_files = list(ds_dir.glob("*.json"))[:3]
        for fp in sample_files:
            try:
                with open(fp, encoding="utf-8") as f:
                    doc = json.load(f)
                raw = doc.get("metadata", {}).get("rawFields", {}) or {}
                if any(k in str(raw).lower() for k in ["conversation", "turn", "history", "dialog"]):
                    multi_turn_count += 1
            except Exception:
                pass

    # Check new multi-turn processed conversations
    multi_turn_processed = 0
    avg_turns = 0.0
    if SPEAKING_PROCESSED_DIR.exists():
        proc_files = list(SPEAKING_PROCESSED_DIR.glob("*.json"))
        multi_turn_processed = len(proc_files)
        print(f"  [M2] Found {multi_turn_processed:,} processed multi-turn conversations")
        if proc_files:
            turn_counts = []
            for fp in proc_files[:200]:
                try:
                    doc = json.loads(fp.read_text())
                    turn_counts.append(doc.get("turn_count", 0))
                except Exception:
                    pass
            avg_turns = sum(turn_counts) / len(turn_counts) if turn_counts else 0.0

    total_all = total_qa_pairs + multi_turn_processed
    status = "READY" if multi_turn_processed >= M2_TARGET else ("NOT READY" if total_all < M2_TARGET else "PARTIAL")
    note = (
        f"Single Q&A pairs: {total_qa_pairs}. "
        f"Multi-turn conversations (speaking_conversations/processed/): {multi_turn_processed:,} "
        f"(avg {avg_turns:.1f} turns each). "
    )
    if negative_band_count > 0:
        note += f" WARNING: {negative_band_count} entries have negative band scores (invalid)."

    return {
        "dataset_breakdown": dataset_counts,
        "total_usable_pairs": total_all,
        "total_qa_pairs": total_qa_pairs,
        "multi_turn_conversations": multi_turn_processed,
        "avg_turns_per_conversation": round(avg_turns, 1),
        "multi_turn_datasets_found": multi_turn_count,
        "negative_band_scores": negative_band_count,
        "target": M2_TARGET,
        "status": status,
        "note": note,
        "sample_entries": sampled,
        "recommendation": (
            "Use 216+216+1615 = ~2,047 single Q&A pairs as seed data. "
            "Generate synthetic multi-turn conversations using base Gemini 2.5 Flash Lite. "
            "Or use HuggingFace datasets with dialogue structure (check chillies__DPO_ielts_writing for pairs)."
        ),
    }


# ─── M3: Grammar Explainer ────────────────────────────────────────────────────

def check_m3_grammar():
    """
    Source: scan ALL HF datasets for grammar-related fields
    Need: (error_sentence, grammar_rule) → explanation pairs
    """
    print("  [M3] Scanning all HF datasets for grammar error/correction pairs...")

    GRAMMAR_FIELD_KEYWORDS = {"error", "correction", "grammar", "mistake", "incorrect", "wrong", "fix", "rule"}

    grammar_datasets = []
    total_grammar_pairs = 0
    sampled = []

    for ds_dir in sorted(HF_DIR.iterdir()):
        if not ds_dir.is_dir():
            continue
        sample_files = list(ds_dir.glob("*.json"))[:5]
        if not sample_files:
            continue

        grammar_fields_found = set()
        for fp in sample_files:
            try:
                with open(fp, encoding="utf-8") as f:
                    doc = json.load(f)
                raw = doc.get("metadata", {}).get("rawFields", {}) or {}
                for key in raw.keys():
                    if any(kw in key.lower() for kw in GRAMMAR_FIELD_KEYWORDS):
                        grammar_fields_found.add(key)
                # Also check content
                content = doc.get("content", {}) or {}
                answer = content.get("sampleAnswer", "") or ""
                if "grammar" in answer.lower()[:100]:
                    grammar_fields_found.add("content.sampleAnswer mentions grammar")
            except Exception:
                continue

        if grammar_fields_found:
            file_count = len(list(ds_dir.glob("*.json")))
            grammar_datasets.append({
                "dataset": ds_dir.name,
                "grammar_fields": sorted(grammar_fields_found),
                "file_count": file_count,
            })
            total_grammar_pairs += file_count

    # Check essays_clean for criteria_feedback.grammar
    print("  [M3] Checking essays_clean for grammar feedback...")
    grammar_feedback_count = 0
    grammar_samples = []
    files = list(ESSAYS_DIR.glob("*.json"))
    for fp in files[:5000]:  # sample first 5000
        try:
            with open(fp, encoding="utf-8") as f:
                doc = json.load(f)
            cf = doc.get("criteria_feedback", {}) or {}
            grammar_fb = cf.get("grammar", "")
            if grammar_fb:
                grammar_feedback_count += 1
                if len(grammar_samples) < 3:
                    grammar_samples.append({
                        "band_grammar": doc.get("band_grammar"),
                        "grammar_feedback_snippet": grammar_fb[:120],
                    })
        except Exception:
            continue

    # Extrapolate to full 41k
    if len(files) > 5000:
        estimated_total = int(grammar_feedback_count / 5000 * len(files))
    else:
        estimated_total = grammar_feedback_count

    # Check new grammar_pairs/processed/ directory
    grammar_processed_count = 0
    if GRAMMAR_PROCESSED_DIR.exists():
        grammar_processed_count = len(list(GRAMMAR_PROCESSED_DIR.glob("*.json")))
        print(f"  [M3] Found {grammar_processed_count:,} processed grammar pairs (grammar_pairs/processed/)")

    total_m3_usable = grammar_processed_count if grammar_processed_count > 0 else estimated_total
    status = "READY" if grammar_processed_count >= M3_TARGET else ("NOT READY" if total_m3_usable < M3_TARGET else "PARTIAL")

    return {
        "hf_datasets_with_grammar_fields": grammar_datasets,
        "essays_clean_grammar_feedback_sampled": grammar_feedback_count,
        "essays_clean_grammar_feedback_estimated_total": estimated_total,
        "grammar_pairs_processed": grammar_processed_count,
        "total_usable_pairs": total_m3_usable,
        "target": M3_TARGET,
        "status": status,
        "sample_entries": grammar_samples,
        "note": (
            "No dedicated grammar error/correction dataset found in HF. "
            f"essays_clean has grammar criteria feedback (~{estimated_total:,} estimated). "
            "These are essay-level grammar comments, NOT sentence-level error/correction pairs. "
            "For M3 fine-tuning: need to extract sentence-level grammar errors from essays + explanations. "
            "Alternatively: Trong Khoi authors 200 grammar rules → these become the knowledge base "
            "(Qdrant retrieval), NOT direct fine-tuning data."
        ),
        "recommendation": (
            "M3 uses RAG (retrieve grammar rule) + Gemini for explanation. "
            "Fine-tuning data: create synthetic pairs using base Gemini: "
            "input=grammar error sentence, output=rule citation + explanation. "
            "Target 300+ pairs should be achievable from Trong Khoi's 200 grammar rules."
        ),
    }


# ─── Main ─────────────────────────────────────────────────────────────────────

def audit_finetune_readiness():
    print("Checking fine-tuning readiness for all 3 Phase 2 modules...")
    print()

    m1 = check_m1_writing()
    m2 = check_m2_speaking()
    m3 = check_m3_grammar()

    output = {
        "M1_writing_comparative": m1,
        "M2_speaking_roleplay": m2,
        "M3_grammar_explainer": m3,
    }

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print()
    print("=" * 60)
    print("=== FINE-TUNING READINESS ===")
    print("=" * 60)

    status_icon = {"READY": "✅", "PARTIAL": "⚠️", "NOT READY": "❌"}

    for label, key, data in [
        ("M1 Writing Comparative", "M1", m1),
        ("M2 Speaking Roleplay",   "M2", m2),
        ("M3 Grammar Explainer",   "M3", m3),
    ]:
        icon = status_icon.get(data["status"], "?")
        print(f"\n{icon} {label}")
        print(f"   Usable pairs: {data['total_usable_pairs']:,} / {data['target']} needed  [{data['status']}]")
        print(f"   Note: {data['note'][:200]}")

    print()
    print("--- Action Items ---")
    if m1["status"] != "READY":
        print("  M1: Need to prepare comparative analysis labels from high/low band essay pairs")
    if m2["status"] != "READY":
        print("  M2: Need synthetic multi-turn conversation data generation")
    if m3["status"] != "READY":
        print("  M3: Need grammar rules from Trong Khoi (200 rules) to generate fine-tuning pairs")
    print()
    print(f"Output saved to: {OUTPUT_FILE}")

    return output


if __name__ == "__main__":
    audit_finetune_readiness()
