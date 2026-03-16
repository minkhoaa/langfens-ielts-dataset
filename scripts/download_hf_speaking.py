#!/usr/bin/env python3
"""
download_hf_speaking.py — Download multi-turn conversation datasets from HuggingFace
Target: 2,000+ multi-turn conversations for M2 Speaking Roleplay fine-tuning

Sources:
- daily_dialog (primary): 11k+ multi-turn English daily conversations
- blended_skill_talk: 5k conversations, topic-diverse
"""

import json
import uuid
from pathlib import Path
from tqdm import tqdm

OUTPUT_DIR = Path(__file__).parent.parent / "speaking_conversations" / "raw"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

TARGET_CONVERSATIONS = 3000

# IELTS-relevant topics from daily_dialog
# daily_dialog categories: 0=ordinary_life, 1=school_life, 2=culture_and_education,
# 3=attitude_and_emotion, 4=relationship, 5=tourism, 6=health, 7=work, 8=politics, 9=finance
IELTS_RELEVANT_TOPICS = {0, 1, 2, 5, 6, 7}  # ordinary, school, culture, tourism, health, work


def detect_ielts_topic(text: str) -> str | None:
    """Detect IELTS-relevant topic from conversation first message."""
    text_lower = text.lower()
    topic_map = {
        "education": ["school", "university", "study", "learn", "education", "student", "teacher", "class", "exam"],
        "travel": ["travel", "trip", "visit", "holiday", "vacation", "tourism", "country", "city", "culture"],
        "health": ["health", "exercise", "diet", "sport", "fitness", "medical", "doctor", "hospital", "wellbeing"],
        "work": ["work", "job", "career", "office", "employee", "business", "company", "profession", "salary"],
        "technology": ["technology", "internet", "computer", "phone", "digital", "online", "social media", "app"],
        "environment": ["environment", "climate", "pollution", "nature", "green", "recycle", "energy", "planet"],
        "food": ["food", "cooking", "restaurant", "eat", "meal", "cuisine", "recipe", "taste"],
        "culture": ["culture", "tradition", "festival", "art", "music", "history", "language", "society"],
        "family": ["family", "parent", "children", "home", "relationship", "friend", "community"],
    }
    for topic, keywords in topic_map.items():
        if any(kw in text_lower for kw in keywords):
            return topic
    return None


def download_ultrachat():
    """
    HuggingFaceH4/ultrachat_200k — 200k multi-turn conversations
    Format: messages = [{role: "user"/"assistant", content: "..."}]
    """
    from datasets import load_dataset

    print("[C1] Downloading HuggingFaceH4/ultrachat_200k ...")
    out_dir = OUTPUT_DIR / "ultrachat"
    out_dir.mkdir(exist_ok=True)

    try:
        ds = load_dataset("HuggingFaceH4/ultrachat_200k", split="train_sft", streaming=True)
        saved = 0

        with tqdm(desc="ultrachat", unit=" conversations") as pbar:
            for item in ds:
                messages = item.get("messages", [])
                if not messages or len(messages) < 4:
                    continue

                # Filter: must start with user, have 4-12 turns
                if messages[0]["role"] != "user":
                    continue
                if len(messages) > 14:
                    messages = messages[:12]

                # Detect IELTS-relevant topic from first message
                first_msg = messages[0].get("content", "")
                topic = detect_ielts_topic(first_msg)
                if not topic:
                    continue  # Skip non-IELTS topics

                # Map user/assistant → examiner/candidate
                turns = []
                for msg in messages:
                    role_map = {"user": "candidate", "assistant": "examiner"}
                    role = role_map.get(msg["role"], msg["role"])
                    text = msg.get("content", "").strip()
                    if text:
                        # Truncate very long turns (keep first 300 chars for IELTS-style brevity)
                        if len(text) > 400:
                            text = text[:400].rsplit(" ", 1)[0] + "..."
                        turns.append({"role": role, "text": text})

                if len(turns) < 4:
                    continue

                ielts_part = "PART_3" if topic in {"environment", "technology", "culture"} else "PART_1"

                doc = {
                    "id": str(uuid.uuid4()),
                    "source_dataset": "ultrachat_200k",
                    "topic": topic,
                    "ielts_part": ielts_part,
                    "turn_count": len(turns),
                    "turns": turns,
                    "ready_for_finetune": True,
                }

                fp = out_dir / f"conv_{saved:06d}.json"
                with open(fp, "w", encoding="utf-8") as f:
                    json.dump(doc, f, ensure_ascii=False)

                saved += 1
                pbar.update(1)

                if saved >= TARGET_CONVERSATIONS:
                    break

        print(f"  ✅ ultrachat: {saved:,} conversations saved")
        return saved

    except Exception as e:
        print(f"  ❌ ultrachat failed: {e}")
        return 0


def download_blended_skill_talk():
    from datasets import load_dataset

    print("[C2] Downloading blended_skill_talk ...")
    out_dir = OUTPUT_DIR / "blended_skill_talk"
    out_dir.mkdir(exist_ok=True)

    try:
        ds = load_dataset("blended_skill_talk", split="train", streaming=True)
        saved = 0

        with tqdm(desc="blended_skill_talk", unit=" conversations") as pbar:
            for item in ds:
                # blended_skill_talk has 'previous_utterance' + 'free_turker_utterance' + 'guided_turker_utterance'
                # Build conversation from available utterances
                prev = item.get("previous_utterance", []) or []
                free_utt = item.get("free_turker_utterance", "")
                guided_utt = item.get("guided_turker_utterance", "")

                if not prev or len(prev) < 2:
                    continue

                turns = []
                for i, utt in enumerate(prev):
                    text = utt.strip() if isinstance(utt, str) else str(utt).strip()
                    if text:
                        role = "examiner" if i % 2 == 0 else "candidate"
                        turns.append({"role": role, "text": text})

                # Add final utterance
                final = (free_utt or guided_utt or "").strip()
                if final:
                    role = "candidate" if len(turns) % 2 == 0 else "examiner"
                    turns.append({"role": role, "text": final})

                if len(turns) < 4:
                    continue

                doc = {
                    "id": str(uuid.uuid4()),
                    "source_dataset": "blended_skill_talk",
                    "topic": "general_conversation",
                    "ielts_part": "PART_1",
                    "turn_count": len(turns),
                    "turns": turns,
                    "ready_for_finetune": True,
                }

                fp = out_dir / f"conv_{saved:06d}.json"
                with open(fp, "w", encoding="utf-8") as f:
                    json.dump(doc, f, ensure_ascii=False)

                saved += 1
                pbar.update(1)

                if saved >= 1000:
                    break

        print(f"  ✅ blended_skill_talk: {saved:,} conversations saved")
        return saved

    except Exception as e:
        print(f"  ❌ blended_skill_talk failed: {e}")
        return 0


def main():
    print("=" * 60)
    print("Phase C: Downloading Speaking Conversation Datasets")
    print("=" * 60)
    print(f"Output: {OUTPUT_DIR}")
    print()

    total = 0
    total += download_ultrachat()
    total += download_blended_skill_talk()

    print()
    print("=" * 60)
    print(f"TOTAL conversations downloaded: {total:,}")
    for d in sorted(OUTPUT_DIR.iterdir()):
        if d.is_dir():
            n = len(list(d.glob("*.json")))
            print(f"  {d.name}: {n:,} files")
    print()
    print("Next: run process_speaking_conversations.py")


if __name__ == "__main__":
    main()
