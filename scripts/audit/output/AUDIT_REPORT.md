# Langfens Phase 2 — Dataset Audit Report
**Generated:** 2026-03-16 11:53

## Executive Summary

| Module | Data Available | Target | Status |
|--------|---------------|--------|--------|
| M1 Writing Comparative | 5,843 pairs | 500 | ✅ READY |
| M2 Speaking Roleplay | 7,510 pairs | 500 | ✅ READY |
| M3 Grammar Explainer | 5,659 pairs | 300 | ✅ READY |
| Grammar Rules | 0 / 200 | 200 | ❌ NOT STARTED |
| Roleplay Scenarios | 0 / 20 | 20 | ❌ NOT STARTED |

## 1. essays_clean/ — Primary Essay Dataset

- **Total files:** 41,146
- **Parse errors:** 0

### Band Score Distribution

| Band | Count | % |
|------|-------|---|
| 1.0 | 975 | 2.4% |
| 1.5 | 4 | 0.0% |
| 2.0 | 269 | 0.7% |
| 2.5 | 73 | 0.2% |
| 3.0 | 202 | 0.5% |
| 3.5 | 220 | 0.5% |
| 4.0 | 1,401 | 3.4% |
| 4.5 | 2,448 | 5.9% |
| 5.0 | 3,260 | 7.9% |
| 5.5 | 5,244 | 12.7% |
| 6.0 | 8,850 | 21.5% |
| 6.5 | 4,837 | 11.8% |
| 7.0 | 3,916 | 9.5% |
| 7.5 | 3,001 | 7.3% |
| 8.0 | 3,097 | 7.5% |
| 8.5 | 1,242 | 3.0% |
| 9.0 | 1,083 | 2.6% |

**Band 7.0+:** 12,339 (30.0%)
**Band 7.5+:** 8,423 (20.5%)
**Band 8.0+:** 5,422 (13.2%)
**Band 9.0:** 1,083

### Quality
- quality_tier=`complete`: 11,347 (27.6%)
- quality_tier=`band_only`: 15,558 (37.8%)
- quality_tier=`scored`: 13,217 (32.1%)
- quality_tier=`essay_only`: 1,024 (2.5%)
- task_type=`TASK_1`: 12,029 (29.2%)
- task_type=`TASK_2`: 29,117 (70.8%)
- Criteria complete (all 4 bands): 12,152 (29.5%)
- Criteria feedback present: 24,376 (59.2%)
- Word count: min=50 | p50=280 | p90=369 | avg=287

### RAG Embedding Readiness (M1 Writing)
- Target: 5,000+ Band 7-9 essays
- Available: 12,339 Band 7+ essays
- Status: ✅ SUFFICIENT

## 2. hf_datasets/ — HuggingFace Datasets

- **Total folders:** 39
- **Total files:** 179,538

### ⚠️ Missing Expected Datasets
- ❌ `vietnanh0802__ielts_writing_training_data_prepared` (referenced in TIMELINE but not found)
- ❌ `JackRong__IELTS-writing-feedback-reasoning` (referenced in TIMELINE but not found)

### Usability by Module

**M1 Writing Comparative:** 17 datasets, 93,084 files
  - `Jackrong__IELTS-writing-feedback-reasoning`
  - `btnotpt__ielts_task_2`
  - `chillies__DPO_ielts_writing`
  - `chillies__IELTS-writing-task-2-evaluation`
  - `chillies__IELTS_essay_human_feedback`
  - `chillies__IELTS_evaluations`
  - `hadeelbkh__IELTS-Writing-Task-2-Instruction-Tuning-Dataset`
  - `hadeelbkh__tokenized-IELTS-writing-task-2-evaluation-DialoGPT-medium`
  - `j-hyeok__CLEAN-IELTS-writing-task-2-evaluation`
  - `karanzrk__ielts`
  - `toppro225__DPO_Dataset_Ielts_Writing_Task1_General_Final`
  - `toppro225__dpo_dataset_ielts_writing_task1_general`
  - `toppro225__ielts_writing`
  - `toppro225__ielts_writing_task1_general`
  - `vietanh0802__ielts_writing_gold_standard_test_set_no_eval`
  - `vietanh0802__ielts_writing_task_2_mismatches_filtered`
  - `vietanh0802__ielts_writing_task_2_mismatches_filtered_structured`
**M2 Speaking Roleplay:** 5 datasets, 4,594 files
  - `Steven111223__IELTs-Speaking-answer`
  - `Steven111223__coherence-speaking-part2-ielts`
  - `felixnatanaelbutarbutar__coherence-ielts-part1-part2`
  - `felixnatanaelbutarbutar__part2-ielts-coherence`
  - `qwertyuiopasdfg__IELTs-Speaking-answer`
**M3 Grammar Explainer:** 0 datasets, 0 files

### Dataset Inventory

| Dataset | Files | Skill | Band% | Usability |
|---------|-------|-------|-------|-----------|
| `123Harr__IELTS-WT2-LLaMa3-1k` | 1,000 | unknown | 0% | none |
| `Batonia__Ielts_Outline` | 198 | unknown | 0% | none |
| `Binhminh1210__ieltswriting_aiannotatedgradingtask` | 429 | writing | 0% | none |
| `IELTS8__academic_qa` | 0 | unknown | 0% | none |
| `Jackrong__IELTS-writing-feedback-reasoning` | 8,946 | writing | 100% | M1_writing_finetune |
| `NicholasHuang__ieltsmaptask` | 0 | unknown | 0% | none |
| `R0b000__Ielts_Project` | 0 | unknown | 0% | none |
| `Steven111223__IELTs-Speaking-answer` | 216 | speaking | 0% | M2_speaking_finetune |
| `Steven111223__coherence-speaking-part2-ielts` | 1,615 | speaking | 100% | M2_speaking_finetune |
| `TraTacXiMuoi__Ielts_writing_task1_academic` | 0 | writing | 0% | none |
| `binhng__scoring_ielts_dataset_v1` | 4,360 | unknown | 0% | none |
| `binhng__scoring_ielts_dataset_v2` | 4,360 | unknown | 0% | none |
| `btnotpt__ielts_task_2` | 10,219 | unknown | 100% | M1_writing_finetune |
| `chillies__DPO_ielts_writing` | 768 | writing | 0% | M1_writing_finetune |
| `chillies__IELTS-writing-task-2-evaluation` | 10,324 | writing | 90% | M1_writing_finetune |
| `chillies__IELTS_essay_human_feedback` | 1,762 | writing | 0% | M1_writing_finetune |
| `chillies__IELTS_evaluations` | 10,407 | unknown | 80% | M1_writing_finetune |
| `duwuonline__ielts_science1_v1` | 0 | unknown | 0% | none |
| `duwuonline__ielts_science1_v2` | 0 | unknown | 0% | none |
| `duwuonline__task2_ielts` | 0 | writing | 0% | none |
| `felixnatanaelbutarbutar__coherence-ielts-part1-par` | 932 | speaking | 100% | M2_speaking_finetune |
| `felixnatanaelbutarbutar__part2-ielts-coherence` | 1,615 | speaking | 100% | M2_speaking_finetune |
| `hadeelbkh__IELTS-Writing-Task-2-Instruction-Tuning` | 10,324 | writing | 0% | M1_writing_finetune |
| `hadeelbkh__tokenized-IELTS-writing-task-2-evaluati` | 9,874 | writing | 80% | M1_writing_finetune |
| `hai2131__IELTS-essays-task-1` | 13,925 | writing | 0% | none |
| `j-hyeok__CLEAN-IELTS-writing-task-2-evaluation` | 7,919 | writing | 100% | M1_writing_finetune |
| `jassiyu__ielts_writing_cleaned` | 541 | writing | 0% | none |
| `karanzrk__ielts` | 1,435 | unknown | 100% | M1_writing_finetune |
| `lijinyang0226__IELTS_dataset_5000_v2` | 5,000 | unknown | 0% | none |
| `mshojaei77__ielts-practice-sentences` | 43,057 | unknown | 0% | none |
| `qwertyuiopasdfg__IELTs-Speaking-answer` | 216 | speaking | 0% | M2_speaking_finetune |
| `toppro225__DPO_Dataset_Ielts_Writing_Task1_General` | 500 | writing | 0% | M1_writing_finetune |
| `toppro225__dpo_dataset_ielts_writing_task1_general` | 248 | writing | 0% | M1_writing_finetune |
| `toppro225__ielts_writing` | 499 | writing | 100% | M1_writing_finetune |
| `toppro225__ielts_writing_task1_general` | 500 | writing | 100% | M1_writing_finetune |
| `vietanh0802__ielts_writing_gold_standard_test_set_` | 100 | writing | 100% | M1_writing_finetune |
| `vietanh0802__ielts_writing_task_2_mismatches_filte` | 9,659 | writing | 100% | M1_writing_finetune |
| `vietanh0802__ielts_writing_task_2_mismatches_filte` | 9,600 | writing | 90% | M1_writing_finetune |
| `vietanh0802__ielts_writing_training_data_prepared` | 8,990 | writing | 0% | none |

## 3. tests/ — Practice Test Dataset

| Directory | Count | Notes |
|-----------|-------|-------|
| tests/valid/ | 655 | Validated, ready to use |
| tests_junk/ | 1,281 | Unusable |
| tests_needs_recrawl/ | 190 | Incomplete, needs re-fetch |
| **TIMELINE expected** | **2,592** | Gap: 1937 unvalidated |

### ⚠️ Discrepancy: 1937 tests not yet validated
TIMELINE says 2,592 but valid=655, junk=1,281, needs_recrawl=190. Total=2,126. Gap=1,937 tests not yet validated.

### Skill Distribution (from questions)
- LISTENING: 466 questions
- READING: 2,040 questions

**Total questions:** 2,506 | **Avg/file:** 3.8
**Question types covered:** 10/19
**Missing types:** CLASSIFICATION, FLOW_CHART, FORM_COMPLETION, MAP_LABEL, MATCHING_ENDINGS, MATCHING_FEATURES, MATCHING_INFORMATION, MULTIPLE_CHOICE_MULTIPLE, MULTIPLE_CHOICE_SINGLE_IMAGE

## 4. Fine-tuning Data Readiness

### ✅ M1 Writing Comparative
- **Usable pairs:** 5,843 / 500 needed
- **Status:** READY
- **Note:** essays_clean has text+band+feedback. j-hyeok has text+band (no structured feedback). Training approach: use high-band essays as 'model' output examples paired with lower-band as 'user' input. Or: use criteria_feedback as ground truth for comparative analysis.

### ✅ M2 Speaking Roleplay
- **Usable pairs:** 7,510 / 500 needed
- **Status:** READY
- **Note:** Single Q&A pairs: 4594. Multi-turn conversations (speaking_conversations/processed/): 2,916 (avg 6.0 turns each).  WARNING: 1476 entries have negative band scores (invalid).
- **Recommendation:** Use 216+216+1615 = ~2,047 single Q&A pairs as seed data. Generate synthetic multi-turn conversations using base Gemini 2.5 Flash Lite. Or use HuggingFace datasets with dialogue structure (check chillies__DPO_ielts_writing for pairs).

### ✅ M3 Grammar Explainer
- **Usable pairs:** 5,659 / 300 needed
- **Status:** READY
- **Note:** No dedicated grammar error/correction dataset found in HF. essays_clean has grammar criteria feedback (~17,659 estimated). These are essay-level grammar comments, NOT sentence-level error/correction pairs. For M3 fine-tuning: need to extract sentence-level grammar errors from essays + explanations. Alternatively: Trong Khoi authors 200 grammar rules → these become the knowledge base (Qdrant retrieval), NOT direct fine-tuning data.
- **Recommendation:** M3 uses RAG (retrieve grammar rule) + Gemini for explanation. Fine-tuning data: create synthetic pairs using base Gemini: input=grammar error sentence, output=rule citation + explanation. Target 300+ pairs should be achievable from Trong Khoi's 200 grammar rules.

## 5. Missing Content (Manual Tasks)

| Item | Owner | Count | Deadline | Status |
|------|-------|-------|----------|--------|
| Grammar Rules (JSON) | Trong Khoi | 0 / 200 | Apr 3 (100) + Apr 24 (200) | ❌ NOT STARTED |
| Roleplay Scenarios (JSON) | Trong Khoi | 0 / 20 | May 1 (10) + May 8 (20) | ❌ NOT STARTED |
| Fine-tuning JSONL M1 | Minh Khoa | 0 / 500+ | Apr 6 | ❌ NOT STARTED |
| Fine-tuning JSONL M2 | Minh Khoa | 0 / 500+ | Apr 20 | ❌ NOT STARTED |
| Fine-tuning JSONL M3 | Minh Khoa | 0 / 300+ | Apr 13 | ❌ NOT STARTED |

## 6. Action Items

### Immediate (Week 1-2)
- [ ] Run this audit: `bash run_audit.sh`
- [ ] Review Band 7-9 essay count from `essays_audit.json`
- [ ] Share grammar_rule_schema.json with Trong Khoi
- [ ] Share scenario_schema.json with Trong Khoi
- [ ] Decide approach for M2 multi-turn training data

### Week 2-3 (Data Pipeline)
- [ ] Run `filter_and_embed.py` to load Band 7-9 essays into Qdrant
- [ ] Prepare M1 fine-tuning JSONL (500+ pairs)
- [ ] Trong Khoi: author 100 grammar rules in JSON format

### Known Issues
- ⚠️ 2 missing HF datasets (JackRong, vietnanh0802) — check if crawl failed
- ⚠️ tests/valid gap: 1,991 tests not yet validated (junk/recrawl pool)
- ⚠️ Speaking coherence dataset has negative band scores — filter before use
- ❌ No grammar error/correction dataset — must create synthetic pairs
