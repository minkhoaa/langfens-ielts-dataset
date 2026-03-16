# scripts/tests/test_generate_answer_keys.py
import json, sys
from pathlib import Path
from unittest.mock import MagicMock
sys.path.insert(0, str(Path(__file__).parent.parent))

SAMPLE_PASSAGE = """
The Industrial Revolution began in Britain in the late 18th century.
Steam power transformed manufacturing and transportation. Cotton mills
employed thousands of workers, including children. By 1850, Britain
produced more than half the world's iron and cotton cloth.
"""

def make_question(idx, prompt, q_type="SHORT_ANSWER"):
    base = {
        "id": f"q-{idx}", "idx": idx, "type": q_type, "skill": "READING",
        "difficulty": 2, "promptMd": prompt, "options": [],
        "blankAcceptTexts": {}, "blankAcceptRegex": {},
        "matchPairs": {}, "orderCorrects": [],
        "shortAnswerAcceptTexts": ["(answer)"], "shortAnswerAcceptRegex": [".*"],
    }
    if q_type == "TRUE_FALSE_NOT_GIVEN":
        base["options"] = [
            {"id": "o1", "idx": 1, "contentMd": "TRUE", "isCorrect": True},
            {"id": "o2", "idx": 2, "contentMd": "FALSE", "isCorrect": False},
            {"id": "o3", "idx": 3, "contentMd": "NOT GIVEN", "isCorrect": False},
        ]
        base["shortAnswerAcceptTexts"] = []
        base["shortAnswerAcceptRegex"] = []
    return base


# ── Task 2: Detection ────────────────────────────────
from generate_answer_keys import is_placeholder_file, is_tfng_all_true_file

def test_detects_placeholder_file():
    data = {"exams": [{"sections": [{"passageMd": SAMPLE_PASSAGE, "questions": [
        make_question(1, "Where did the revolution begin? _______"),
        make_question(2, "What powered the mills? _______"),
    ]}]}]}
    assert is_placeholder_file(data) is True

def test_ignores_file_with_real_answers():
    q = make_question(1, "Where?")
    q["shortAnswerAcceptTexts"] = ["Britain"]
    q["shortAnswerAcceptRegex"] = []
    data = {"exams": [{"sections": [{"passageMd": SAMPLE_PASSAGE, "questions": [q]}]}]}
    assert is_placeholder_file(data) is False

def test_ignores_file_with_no_short_answer():
    q = make_question(1, "Britain led the revolution.", "TRUE_FALSE_NOT_GIVEN")
    data = {"exams": [{"sections": [{"passageMd": SAMPLE_PASSAGE, "questions": [q]}]}]}
    assert is_placeholder_file(data) is False

def test_detects_tfng_all_true():
    q = make_question(1, "Britain led the revolution.", "TRUE_FALSE_NOT_GIVEN")
    data = {"exams": [{"sections": [{"passageMd": SAMPLE_PASSAGE, "questions": [q, q, q]}]}]}
    assert is_tfng_all_true_file(data) is True

def test_ignores_tfng_mixed():
    q_true = make_question(1, "Britain led.", "TRUE_FALSE_NOT_GIVEN")
    q_false = make_question(2, "France led.", "TRUE_FALSE_NOT_GIVEN")
    q_false["options"][0]["isCorrect"] = False
    q_false["options"][1]["isCorrect"] = True  # FALSE is correct
    data = {"exams": [{"sections": [{"passageMd": SAMPLE_PASSAGE,
                                     "questions": [q_true, q_true, q_true, q_false, q_false]}]}]}
    assert is_tfng_all_true_file(data) is False


# ── Task 3: SHORT_ANSWER generation ─────────────────
from generate_answer_keys import generate_short_answers, apply_short_answers

def test_generate_short_answers_returns_answers():
    mock_client = MagicMock()
    mock_client.chat.completions.create.return_value = MagicMock(
        choices=[MagicMock(message=MagicMock(content=json.dumps({
            "answers": [
                {"idx": 1, "answer": "Britain", "confidence": "high"},
                {"idx": 2, "answer": "steam power", "confidence": "high"},
            ]
        })))]
    )
    questions = [
        make_question(1, "Where did the revolution begin? _______"),
        make_question(2, "What powered the mills? _______"),
    ]
    result = generate_short_answers(SAMPLE_PASSAGE, questions, mock_client)
    assert len(result) == 2
    assert result[0]["answer"] == "Britain"
    assert result[0]["confidence"] == "high"

def test_apply_short_answers_updates_question():
    q = make_question(1, "Where? _______")
    answers = [{"idx": 1, "answer": "Britain", "confidence": "high"}]
    updated = apply_short_answers([q], answers, min_confidence="medium")
    assert updated[0]["shortAnswerAcceptTexts"] == ["Britain"]
    assert updated[0]["shortAnswerAcceptRegex"] == []

def test_skips_low_confidence():
    q = make_question(1, "Where? _______")
    answers = [{"idx": 1, "answer": "somewhere", "confidence": "low"}]
    updated = apply_short_answers([q], answers, min_confidence="medium")
    assert updated[0]["shortAnswerAcceptTexts"] == ["(answer)"]

def test_apply_accepts_medium_confidence():
    q = make_question(1, "Where? _______")
    answers = [{"idx": 1, "answer": "northern Britain", "confidence": "medium"}]
    updated = apply_short_answers([q], answers, min_confidence="medium")
    assert updated[0]["shortAnswerAcceptTexts"] == ["northern Britain"]


# ── Task 4: TFNG regeneration ────────────────────────
from generate_answer_keys import generate_tfng_questions, build_tfng_question

def test_generate_tfng_questions_returns_balanced():
    mock_client = MagicMock()
    mock_client.chat.completions.create.return_value = MagicMock(
        choices=[MagicMock(message=MagicMock(content=json.dumps({
            "questions": [
                {"statement": "Britain led the revolution.", "answer": "TRUE"},
                {"statement": "The revolution started in France.", "answer": "FALSE"},
                {"statement": "Steam power improved transportation.", "answer": "TRUE"},
                {"statement": "Workers earned high wages.", "answer": "FALSE"},
                {"statement": "Parliament supported child labor.", "answer": "NOT GIVEN"},
            ]
        })))]
    )
    result = generate_tfng_questions(SAMPLE_PASSAGE, 5, mock_client)
    assert len(result) == 5
    answers = [r["answer"] for r in result]
    assert "TRUE" in answers
    assert "FALSE" in answers
    assert "NOT GIVEN" in answers

def test_build_tfng_question_schema():
    q = build_tfng_question(1, "Britain led the revolution.", "TRUE")
    assert q["type"] == "TRUE_FALSE_NOT_GIVEN"
    assert q["promptMd"] == "Britain led the revolution."
    correct = [o for o in q["options"] if o["isCorrect"]]
    assert len(correct) == 1
    assert correct[0]["contentMd"] == "TRUE"

def test_build_tfng_question_false():
    q = build_tfng_question(2, "France led the revolution.", "FALSE")
    correct = [o for o in q["options"] if o["isCorrect"]]
    assert correct[0]["contentMd"] == "FALSE"

def test_build_tfng_question_not_given():
    q = build_tfng_question(3, "Workers were well paid.", "NOT GIVEN")
    correct = [o for o in q["options"] if o["isCorrect"]]
    assert correct[0]["contentMd"] == "NOT GIVEN"
    assert q["shortAnswerAcceptTexts"] == []
