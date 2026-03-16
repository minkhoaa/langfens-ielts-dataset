# scripts/tests/test_cleanup_pass_a.py
import json, sys, pytest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

# ── Fixtures ──────────────────────────────────────
def make_essay(**overrides):
    base = {
        "id": "test-uuid",
        "source_url": "https://huggingface.co/datasets/vietanh0802/test",
        "task_type": "TASK_2",
        "topic": "Some people think X. Discuss both views.",
        "essay_text": "In today's world, X is debated widely...",
        "word_count": 300,
        "band_overall": 6.0,
        "band_task_response": 6.0,
        "band_coherence": 6.0,
        "band_lexical": 6.0,
        "band_grammar": 6.0,
        "criteria_feedback": None,
        "level": "B2",
        "quality_tier": "complete",
    }
    base.update(overrides)
    return base


def make_question(**overrides):
    base = {
        "id": "q-uuid",
        "idx": 1,
        "type": "SHORT_ANSWER",
        "skill": "READING",
        "difficulty": 2,
        "promptMd": "What is the main idea? _______",
        "options": [],
        "blankAcceptTexts": {},
        "blankAcceptRegex": {},
        "matchPairs": {},
        "orderCorrects": [],
        "shortAnswerAcceptTexts": ["technology"],
        "shortAnswerAcceptRegex": [],
    }
    base.update(overrides)
    return base


# ── Stage 1: Jackrong ────────────────────────────
from cleanup_pass_a import is_jackrong, fix_jackrong_fields

def test_is_jackrong_detects_source():
    essay = make_essay(source_url="https://huggingface.co/datasets/Jackrong/IELTS-writing-feedback-reasoning")
    assert is_jackrong(essay) is True

def test_is_jackrong_ignores_others():
    essay = make_essay(source_url="https://huggingface.co/datasets/vietanh0802/test")
    assert is_jackrong(essay) is False

def test_fix_jackrong_splits_topic():
    student_essay = ("I strongly believe that X is important for society and the global economy. "
                     "There are many reasons why people hold this view and evidence supports it. "
                     "First, economic growth depends on innovation and collaboration across sectors.")
    essay = make_essay(
        source_url="https://huggingface.co/datasets/Jackrong/IELTS-writing-feedback-reasoning",
        topic=f"Some people think X. Discuss both views and give your opinion.\n\n{student_essay}",
        essay_text="**Introduction**\nHello, I am an IELTS examiner...",
        word_count=10,
    )
    result = fix_jackrong_fields(essay)
    assert result["topic"] == "Some people think X. Discuss both views and give your opinion."
    assert result["essay_text"] == student_essay
    assert result["word_count"] == len(student_essay.split())
    assert "_original_essay_text" in result

def test_fix_jackrong_preserves_band_scores():
    essay = make_essay(
        source_url="https://huggingface.co/datasets/Jackrong/IELTS-writing-feedback-reasoning",
        topic="Prompt here.\n\nStudent essay here with more words to count properly now.",
        essay_text="LLM eval here",
        band_overall=6.5,
        band_task_response=6.0,
    )
    result = fix_jackrong_fields(essay)
    assert result["band_overall"] == 6.5
    assert result["band_task_response"] == 6.0

def test_fix_jackrong_no_double_newline_skips():
    essay = make_essay(
        source_url="https://huggingface.co/datasets/Jackrong/IELTS-writing-feedback-reasoning",
        topic="Only one paragraph here, no separator.",
        essay_text="LLM eval",
    )
    result = fix_jackrong_fields(essay)
    assert result["topic"] == "Only one paragraph here, no separator."
    assert result.get("_skipped_reason") == "no_separator"


# ── Stage 2: lijinyang ────────────────────────────
from cleanup_pass_a import is_lijinyang_unrecoverable

def test_detects_lijinyang_with_ai_eval():
    essay = make_essay(
        source_url="https://huggingface.co/datasets/lijinyang0226/IELTS_dataset_5000_v2",
        essay_text="## Task Achievement:\n- The candidate has addressed the task...",
    )
    assert is_lijinyang_unrecoverable(essay) is True

def test_detects_lijinyang_bold_header():
    essay = make_essay(
        source_url="https://huggingface.co/datasets/lijinyang0226/IELTS_dataset_5000_v2",
        essay_text="**Task Achievement:**\n- The candidate...",
    )
    assert is_lijinyang_unrecoverable(essay) is True

def test_ignores_non_lijinyang():
    essay = make_essay(
        source_url="https://huggingface.co/datasets/vietanh0802/test",
        essay_text="## Task Achievement:\n- something",
    )
    assert is_lijinyang_unrecoverable(essay) is False

def test_ignores_lijinyang_with_real_essay():
    essay = make_essay(
        source_url="https://huggingface.co/datasets/lijinyang0226/IELTS_dataset_5000_v2",
        essay_text="In today's society, many people believe that...",
    )
    assert is_lijinyang_unrecoverable(essay) is False


# ── Stage 3: hadeelbkh ───────────────────────────
from cleanup_pass_a import is_hadeelbkh_contaminated, extract_hadeelbkh_fields

_HADEEL_SAMPLE = (
    "You are an expert IELTS examiner. Your task is to evaluate the following essay "
    "based on the provided prompt.\n\nProvide a detailed evaluation...\n\n"
    "**Prompt:**\nSome people think robots are important. Discuss both views.\n\n"
    "**Essay:**\nRobots have become increasingly prevalent in our society. "
    "Many argue that they are essential for progress and development of mankind.\n\n"
    "**Task Response**: 5.0 The candidate addressed the task partially."
)

def test_detects_hadeelbkh():
    essay = make_essay(essay_text=_HADEEL_SAMPLE)
    assert is_hadeelbkh_contaminated(essay) is True

def test_ignores_clean_essay():
    essay = make_essay(essay_text="In today's world, technology plays an important role.")
    assert is_hadeelbkh_contaminated(essay) is False

def test_extracts_prompt_and_essay():
    essay = make_essay(essay_text=_HADEEL_SAMPLE, topic="Essay #123 from hadeelbkh")
    result = extract_hadeelbkh_fields(essay)
    assert result["topic"] == "Some people think robots are important. Discuss both views."
    assert "Robots have become increasingly prevalent" in result["essay_text"]
    assert "Task Response" not in result["essay_text"]
    assert result["word_count"] > 10

def test_extraction_fallback_on_no_match():
    essay = make_essay(essay_text="You are an expert IELTS examiner but no markers here")
    result = extract_hadeelbkh_fields(essay)
    assert result.get("_skipped_reason") == "markers_not_found"


# ── Stage 4: Feedback cleanup ─────────────────────
from cleanup_pass_a import strip_feedback_band_prefix, strip_feedback_score_lines, detect_copy_paste_feedback

def test_strips_numeric_prefix():
    assert strip_feedback_band_prefix("5.5 The candidate addressed...") == "The candidate addressed..."
    assert strip_feedback_band_prefix("4 The essay lacks...") == "The essay lacks..."
    assert strip_feedback_band_prefix("The essay is good") == "The essay is good"

def test_strips_score_lines():
    fb = "Good essay.\n- Suggested Band Score: 5\nMore text."
    result = strip_feedback_score_lines(fb)
    assert "Suggested Band Score" not in result
    assert "Good essay." in result

def test_strips_suggested_band_score_variants():
    for variant in [
        "- Suggested Band Score: 6.5",
        "Suggested Band Score (Task Achievement): 7",
        "* Suggested Band Score: 5.0",
    ]:
        assert "Suggested Band Score" not in strip_feedback_score_lines(variant)

def test_detects_copy_paste_feedback():
    feedback = {
        "task_response": "The candidate has addressed the given task by providing relevant arguments.",
        "coherence": "The candidate has addressed the given task by providing relevant arguments.",
        "lexical": "Different feedback about vocabulary.",
        "grammar": "Grammar feedback here.",
    }
    assert detect_copy_paste_feedback(feedback) is True

def test_no_copy_paste_when_different():
    feedback = {
        "task_response": "The essay addresses the task well with relevant points.",
        "coherence": "Transitions are smooth and paragraphs flow logically.",
        "lexical": "Vocabulary range is adequate but repetitive.",
        "grammar": "Some grammatical errors present but comprehensible.",
    }
    assert detect_copy_paste_feedback(feedback) is False


# ── Stage 5: Band validation ──────────────────────
from cleanup_pass_a import check_band_inconsistency

def test_flags_large_discrepancy():
    essay = make_essay(
        band_overall=8.5,
        band_task_response=5.0, band_coherence=5.0,
        band_lexical=5.0, band_grammar=5.0,
        quality_tier="complete"
    )
    result = check_band_inconsistency(essay)
    assert result["_band_inconsistency"] is True
    assert result["quality_tier"] == "scored"

def test_no_flag_on_consistent_bands():
    essay = make_essay(
        band_overall=6.5,
        band_task_response=6.0, band_coherence=7.0,
        band_lexical=6.5, band_grammar=6.5,
        quality_tier="complete"
    )
    result = check_band_inconsistency(essay)
    assert result.get("_band_inconsistency") is not True

def test_skips_when_criteria_missing():
    essay = make_essay(
        band_overall=6.5,
        band_task_response=None, band_coherence=None,
        band_lexical=None, band_grammar=None,
        quality_tier="band_only"
    )
    result = check_band_inconsistency(essay)
    assert result["quality_tier"] == "band_only"


# ── Stage 6: Domain purge ─────────────────────────
from cleanup_pass_a import is_junk_domain, has_non_ascii_passage

def test_flags_known_junk_domains():
    for url in [
        "https://www.pw.live/school-prep/physics",
        "https://ottawa-english.com/test-prep",
        "https://tuhocielts.vn/expert-on-cambridge",
        "https://uspeak.io/blog/celpip-tips",
        "https://admissify.com/blog/pte-mock",
        "https://tienganhedu.com/listening-framework",
        "https://langogh.com/blog/ielts-mock",
        "https://edvoy.com/articles/ielts",
        "https://prepedu.com/ielts-tips",
        "https://www.cambridgeenglish.org/find-a-centre",
    ]:
        assert is_junk_domain(url) is True, f"Should flag: {url}"

def test_passes_valid_ielts_domains():
    for url in [
        "https://www.ielts-mentor.com/reading-sample/gt-reading/82-work-travel",
        "https://mini-ielts.com/reading/practice/test-12",
        "https://ieltsliz.com/reading-lesson/",
    ]:
        assert is_junk_domain(url) is False, f"Should pass: {url}"

def test_detects_vietnamese_passage():
    data = {"exams": [{"sections": [{"passageMd": "Bạn đang hoang mang không biết " * 20}]}]}
    assert has_non_ascii_passage(data) is True

def test_passes_english_passage():
    data = {"exams": [{"sections": [{"passageMd": "The quick brown fox jumps over the lazy dog. " * 10}]}]}
    assert has_non_ascii_passage(data) is False


# ── Stage 7: Question/passage fix ────────────────
from cleanup_pass_a import (
    is_placeholder_question, is_tfng_all_true, is_prompt_not_a_question,
    clean_passage_md, has_broken_matching,
)

def test_detects_placeholder_answer():
    q = make_question(shortAnswerAcceptTexts=["(answer)"], shortAnswerAcceptRegex=[".*"])
    assert is_placeholder_question(q) is True

def test_passes_real_answer():
    q = make_question(shortAnswerAcceptTexts=["technology"], shortAnswerAcceptRegex=[])
    assert is_placeholder_question(q) is False

def test_detects_tfng_all_true():
    questions = [
        make_question(type="TRUE_FALSE_NOT_GIVEN", options=[
            {"id": "x", "idx": 1, "contentMd": "TRUE", "isCorrect": True},
            {"id": "y", "idx": 2, "contentMd": "FALSE", "isCorrect": False},
            {"id": "z", "idx": 3, "contentMd": "NOT GIVEN", "isCorrect": False},
        ]) for _ in range(5)
    ]
    assert is_tfng_all_true(questions) is True

def test_passes_mixed_tfng():
    """3 TRUE, 1 FALSE, 1 NOT GIVEN correct = 60% TRUE, below 90% threshold."""
    def make_tfng(correct_option):
        return make_question(type="TRUE_FALSE_NOT_GIVEN", options=[
            {"id": "a", "idx": 1, "contentMd": "TRUE", "isCorrect": correct_option == "TRUE"},
            {"id": "b", "idx": 2, "contentMd": "FALSE", "isCorrect": correct_option == "FALSE"},
            {"id": "c", "idx": 3, "contentMd": "NOT GIVEN", "isCorrect": correct_option == "NOT GIVEN"},
        ])
    questions = [make_tfng("TRUE"), make_tfng("TRUE"), make_tfng("TRUE"),
                 make_tfng("FALSE"), make_tfng("NOT GIVEN")]
    assert is_tfng_all_true(questions) is False

def test_detects_raw_passage_extract():
    q = make_question(promptMd="The company was founded in 1984 and expanded rapidly.")
    assert is_prompt_not_a_question(q) is True

def test_passes_real_question():
    q = make_question(promptMd="What year was the company founded? _______")
    assert is_prompt_not_a_question(q) is False

def test_passes_fill_in_blank():
    q = make_question(promptMd="The company expanded in _______ after initial success.")
    assert is_prompt_not_a_question(q) is False

def test_cleans_instruction_artifacts():
    passage = "Good content here.\n\nChoose NO MORE THAN TWO WORDS from the text.\n\nMore content."
    cleaned = clean_passage_md(passage)
    assert "Choose NO MORE THAN" not in cleaned
    assert "Good content here." in cleaned

def test_cleans_answer_key_lines():
    passage = "Passage text.\n\n15. family business\n16. training\n17. accommodation"
    cleaned = clean_passage_md(passage)
    assert "15. family business" not in cleaned
    assert "Passage text." in cleaned

def test_cleans_nav_text():
    passage = "Text content.\n\nNeed an explanation for the answers provided?\n\nVisit 'Answer Explanation'"
    cleaned = clean_passage_md(passage)
    assert "Need an explanation" not in cleaned

def test_only_strips_trailing_answer_keys():
    """Answer-key pattern should NOT strip numbered sentences mid-passage."""
    passage = "1. The first revolution began in Britain.\n2. It spread to Europe later.\n\n15. family\n16. training"
    cleaned = clean_passage_md(passage)
    assert "The first revolution began in Britain." in cleaned
    assert "15. family" not in cleaned

def test_detects_broken_matching_single_chars():
    questions = [make_question(type="MATCHING_HEADING", matchPairs={"Q1": "i", "Q2": "ii"})]
    assert has_broken_matching(questions) is True

def test_detects_broken_matching_yes_no():
    questions = [make_question(type="MATCHING_INFORMATION", matchPairs={"Q1": "yes", "Q2": "no"})]
    assert has_broken_matching(questions) is True

def test_passes_valid_matching():
    questions = [make_question(type="MATCHING_HEADING",
                               matchPairs={"Q1": "The History of Science", "Q2": "Modern Applications"})]
    assert has_broken_matching(questions) is False
