# LANGFENS — ULTIMATE STRICT IMPORT SCHEMA
> **Full-Stack Data Contract** · Reverse-engineered 2026-03-05  
> Sources scanned:
> - `scripts/crawler/exam-import.schema.json` ← **JSON Schema ground truth** (19 types)
> - `services/exam-service/Domains/Entities/ExamSection.cs`, `ExamQuestion.cs`, `ExamOption.cs`, `ExamQuestionGroup.cs`
> - `services/exam-service/Contracts/Exams/Dto.Admin.cs`, `Dto.Internal.cs`, `Dto.Public.cs`
> - `services/attempt-service/Features/Helpers/Grader.cs`, `IeltsBandConverter.cs`
> - `scripts/pipeline_v2/models.py`, `invariants.py`, `schema_enforcer.py`
> - `.agent/workflows/ielts-data-format.md`, `ielts-reading-pipeline.md`, `ielts-listening-pipeline.md`
> - **`langfens-fe-app/src/lib/mapApiQuestionToUi.ts`** ← FE mapping engine
> - **`langfens-fe-app/src/app/store/useAttemptStore.ts`** ← FE runtime types
> - **`langfens-fe-app/src/app/do-test/.../components/`** ← All 8 question UI components
> - `deploy/seeds/*.sql` — real SQL seed ground truth

---

## ⚠️ PRIME DIRECTIVE

> **All scraping scripts MUST produce data that satisfies THREE layers simultaneously:**
> 1. **JSON Schema** (`exam-import.schema.json`) — structural types, required fields, enum values
> 2. **Backend grader contracts** (`Grader.cs`, `invariants.py`) — answer key formats, blank patterns
> 3. **Frontend rendering contracts** (`mapApiQuestionToUi.ts`, React components) — option `id`, `flowChartNodes`, `contentMd` format
>
> **Data failing ANY layer goes to `/home/khoa/dataset_ielts/failed_validation/` with `source_url` attached.**

---

## PART 1 — JSON SCHEMA STRICT RULES (Backend Validation Layer)

### 1.1 Root Object
```json
{
  "schemaVersion": "1.0.0",
  "exams": [ /* array, minItems: 1 */ ]
}
```
- `schemaVersion` → string, pattern `^\d+\.\d+\.\d+$`, **required**
- `exams` → array, minItems 1, **required**
- `additionalProperties: false` — no extra keys

### 1.2 Exam Object — Required Fields
| Field | Type | Constraints |
|-------|------|-------------|
| `id` | uuid string | RFC 4122, pre-generated |
| `slug` | string | `^[a-z0-9]+(?:-[a-z0-9]+)*$`, 3–128 chars |
| `title` | string | minLen 1 |
| `category` | enum | `IELTS` \| `TOEIC` \| `VSTEP` \| `PLACEMENT` |
| `level` | enum | `A1` \| `A2` \| `B1` \| `B2` \| `C1` \| `C2` |
| `durationMin` | integer | ≥ 1 |
| `sections` | array | minItems 1 |

Optional: `descriptionMd` (string\|null), `status` (default `"DRAFT"`)

### 1.3 Section Object — Required Fields
| Field | Type | Constraints |
|-------|------|-------------|
| `id` | uuid | required |
| `idx` | integer | ≥ 1 (1-based) |
| `title` | string | minLen 1 |
| `questions` | array | minItems 1 |

Optional: `instructionsMd` (string\|null), `passageMd` (string\|null), `audioUrl` (string\|null), `transcriptMd` (string\|null)

> **NOTE:** `passageMd` is NOT in `exam-import.schema.json` but IS in the DB entity (`ExamSection.PassageMd`), the Admin DTO (`AdminSectionUpsert.PassageMd`), the pipeline (`sections[].passage_md`), and the Frontend store (`AttemptSection.passageMd`). The importer maps it. **ALWAYS populate `passageMd` for Reading sections.**

### 1.4 Question Object — ALL 13 FIELDS REQUIRED
| Field | Type | Default when unused |
|-------|------|---------------------|
| `id` | uuid | pre-generated |
| `idx` | integer 1–50 | sequential |
| `type` | enum (19 values) | — |
| `skill` | enum | `READING`\|`LISTENING`\|`WRITING`\|`SPEAKING` |
| `difficulty` | integer ≥ 1 | `2` |
| `promptMd` | string | minLen 1 |
| `options` | array | `[]` |
| `blankAcceptTexts` | object\|null | `{}` |
| `blankAcceptRegex` | object\|null | `{}` |
| `matchPairs` | object\|null | `{}` |
| `orderCorrects` | array\|null | `[]` |
| `shortAnswerAcceptTexts` | array\|null | `[]` |
| `shortAnswerAcceptRegex` | array\|null | `[]` |

Optional: `explanationMd` (string\|null)

### 1.5 Option Object
| Field | Type | Constraints |
|-------|------|-------------|
| `id` | uuid | **CRITICAL — FE uses `opt.id` as answer value** |
| `idx` | integer | ≥ 1 |
| `contentMd` | string | minLen 1 |
| `isCorrect` | boolean | exactly 1 true for single-choice |

---

## PART 2 — FRONTEND RENDERING RULES (UI Layer)

> Source: `langfens-fe-app/src/lib/mapApiQuestionToUi.ts`  
> This file is the **single translation layer** between Backend API → UI components.

### 2.1 Type → UI Component Mapping

| Backend `type` | `uiKind` | UI Component | Answer format stored |
|----------------|----------|--------------|---------------------|
| `TRUE_FALSE_NOT_GIVEN` | `choice_single` | `QuestionCard` (radio) | `opt.id` string |
| `YES_NO_NOT_GIVEN` | `choice_single` | `QuestionCard` (radio) | `opt.id` string |
| `MULTIPLE_CHOICE_SINGLE` | `choice_single` | `QuestionCard` (radio) | `opt.id` string |
| `MULTIPLE_CHOICE_SINGLE_IMAGE` | `choice_single` | `QuestionCard` (radio) | `opt.id` string |
| `CLASSIFICATION` | `choice_single` | `QuestionCard` (radio) | `opt.id` string |
| `MULTIPLE_CHOICE_MULTIPLE` | `choice_multiple` | `MultiCheckboxCard` | `JSON.stringify([opt.id, ...])` |
| `SUMMARY_COMPLETION` | `completion` | `SummaryCompletionCard` | `"ans1\nans2\nans3"` (newline-joined) |
| `TABLE_COMPLETION` | `completion` | `SummaryCompletionCard` | `"ans1\nans2\nans3"` |
| `NOTE_COMPLETION` | `completion` | `SummaryCompletionCard` | `"ans1\nans2\nans3"` |
| `FORM_COMPLETION` | `completion` | `SummaryCompletionCard` | `"ans1\nans2\nans3"` |
| `SENTENCE_COMPLETION` | `completion` | `SummaryCompletionCard` | `"ans1\nans2\nans3"` |
| `SHORT_ANSWER` | `completion` | `SummaryCompletionCard` | single string |
| `DIAGRAM_LABEL` | `completion` | `SummaryCompletionCard` | `"ans1\nans2\nans3"` |
| `MAP_LABEL` | `completion` | `SummaryCompletionCard` | `"ans1\nans2\nans3"` |
| `MATCHING_HEADING` | `matching_heading` | `HeadingDropdown` (select) | roman numeral string `"i"`, `"iv"` |
| `MATCHING_INFORMATION` (with Word List) | `matching_information` | `WordListCompletionCard` | `"A\nB\nC"` (newline-joined letter) |
| `MATCHING_INFORMATION` (without Word List) | `matching_paragraph` | inline input | single letter `A`–`F` |
| `MATCHING_FEATURES` | `matching_letter` | `MatchingLetterCard` | single letter `A`–`J` |
| `MATCHING_ENDINGS` | `matching_letter` | `MatchingLetterCard` | single letter `A`–`J` |
| `FLOW_CHART` | `flow_chart` | `FlowChartCard` | `JSON.stringify(["label1","label2",...])` |

### 2.2 Critical FE Rules Derived from Source Code

#### RULE FE-1: Option `id` IS the Answer Value for Choice Types
```typescript
// mapApiQuestionToUi.ts lines 73-80
choices: (q.options ?? []).map((opt) => ({
  value: opt.id,   // ← THE UUID BECOMES THE ANSWER VALUE
  label: normalizeOptionLabel(opt.contentMd),
})),
```
> ❌ If `options[].id` is empty string or missing → answer submission broken forever.  
> ✅ Every option MUST have a pre-generated UUID.

#### RULE FE-2: Option Label Normalization (Letter Prefix Stripped)
```typescript
// normalizeOptionLabel: strips "A. " prefix for display
"A. The treaty was signed" → label: "The treaty was signed"
"TRUE"                     → label: "TRUE"  (no prefix to strip)
"i. A heading title"       → NOT stripped (lowercase letter — only A-Z stripped)
```
> The stripping only applies to `^[A-Z]\.\s+(.*)$` pattern.  
> Keep the `A. ` prefix in `contentMd` — it's needed for HeadingDropdown value extraction (see FE-4).

#### RULE FE-3: SummaryCompletionCard Blank Detection
```typescript
// tokenizeNotes uses: /_{3,}/g
// splitInstructionAndNotes splits on "answer sheet" keyword
```
- **Blank detection:** `_{3,}` (3 or more underscores) → renders `<input>`
- **Instruction split:** Text before "answer sheet" → grey instruction box
- **Answer packing:** multiple blanks joined by `"\n"`: `"answer1\nanswer2\nanswer3"`
- **Answer unpacking:** `value.split("\n")` → `values[0]`, `values[1]`, `values[2]`

#### RULE FE-4: HeadingDropdown Value Extraction (MATCHING_HEADING)
```typescript
// HeadingDropdown.tsx line 47
value={opt.contentMd.split(".")[0].trim()}  // e.g. "i", "ii", "v"
```
- Option `contentMd` MUST be `"i. Full heading text"` (roman numeral + dot)
- The stored answer = roman numeral only: `"vi"`, NOT `"vi. The title"`
- If dot is missing → value becomes the full string → grader mismatch

#### RULE FE-5: MatchingLetterCard Input Validation
```typescript
// MatchingLetterCard.tsx
if (!/^[A-J]$/.test(v)) return;  // Silently rejects anything outside A-J
```
- `matchPairs` answers MUST be uppercase `A`–`J` only
- `a`–`j` (lowercase) → rejected silently (never submitted)
- `K`–`Z` → rejected silently

#### RULE FE-6: FlowChartCard — `flowChartNodes` is a Separate Field
```typescript
// useAttemptStore.ts
flowChartNodes?: FlowChartNode[];  // { key: string; label: string }[]

// mapApiQuestionToUi.ts
if (uiKind === "flow_chart") {
  return { ...base, flowChartNodes: q.flowChartNodes ?? [] };
}
```
- `FLOW_CHART` questions send back `flowChartNodes` from the API — this is a **derived field**
- The import JSON uses `orderCorrects: ["slug-1", "slug-2", ...]` (backend key order)
- The API response transforms this into `flowChartNodes: [{key, label}]` for FE
- **Scraper must populate `orderCorrects` with slug-format strings** (the API does the `key→label` mapping)

#### RULE FE-7: PassageView receives `{ title, content }` Props
```typescript
// PassageView.tsx Props
interface PassageViewProps {
  passage: { title: string; content: string };  // content = passageMd
  imageUrl?: string;
  attemptId?: string;
  sectionId?: string;
}
```
- `passage.content` = the `passageMd` field from `AttemptSection`
- `passage.title` = the `section.title`
- Paragraph label rendering: `**Paragraph A.**\n` in passageMd → FE renders as marginal `[A]` label

#### RULE FE-8: MATCHING_INFORMATION — Two Modes
```typescript
// mapApiQuestionToUi.ts — decides mode by scanning promptMd
function isWordListBlank(promptMd: string): boolean {
  return s.includes("**Word List:**") && s.includes("___");
}
// With Word List  → uiKind: "matching_information" → WordListCompletionCard
// Without Word List → uiKind: "matching_paragraph" → inline letter input (A-F only)
```

**Word List mode** (matching_information): `promptMd` must contain:
```markdown
Fill in blanks from the word list:

___[0] and ___[1] are used...

**Word List:**
A. word one
B. word two
C. word three
```

**Paragraph mode** (matching_paragraph): simple letter input, restricted to `A-F`:
```typescript
e.target.value.toUpperCase().replace(/[^A-F]/g, "")
```

#### RULE FE-9: QuestionPanel Group Instructions
```typescript
// QuestionPanel builds: groupInstructionByIdx = { [startIdx]: instructionMd }
// Renders a blue "group header" box BEFORE the first question of each group
```
- Group instructions come from `AttemptQuestionGroup.instructionMd`
- This maps to `ExamQuestionGroup.InstructionMd` in the DB
- For pipeline: each `question_group` in the JSON has its own `instruction_md`
- **Do NOT embed the group instruction inside `promptMd`** — it will render twice

#### RULE FE-10: `\n` Escape Handling in All Components
```typescript
// Every component that renders text does:
stem.replace(/\\n/g, "\n")
```
- JSON strings with literal `\\n` sequences are correctly unescaped by FE
- Standard JSON `\n` (actual newline) also works
- Prefer literal `\n` in JSON strings for readability

#### RULE FE-11: MCQ_MULTIPLE Answer Format
```typescript
// MultiCheckboxCard stores: JSON.stringify([optId1, optId2])
// On submit: selectedOptionIds = JSON.parse(value)
```
- Answer payload = `["uuid-a", "uuid-b"]` as JSON string
- Order does not matter (grader checks set membership)
- `isCorrect: true` on each correct option

---

## PART 3 — COMPLETE TYPE → FIELDS MATRIX

| # | `type` | `options` | `blankAcceptTexts` | `matchPairs` | `orderCorrects` | `shortAnswerAcceptTexts` | FE component |
|---|--------|-----------|-------------------|--------------|-----------------|--------------------------|--------------|
| 1 | `TRUE_FALSE_NOT_GIVEN` | ✅ exactly 3 | `{}` | `{}` | `[]` | `[]` | QuestionCard (radio) |
| 2 | `YES_NO_NOT_GIVEN` | ✅ exactly 3 | `{}` | `{}` | `[]` | `[]` | QuestionCard (radio) |
| 3 | `MULTIPLE_CHOICE_SINGLE` | ✅ 3–5 | `{}` | `{}` | `[]` | `[]` | QuestionCard (radio) |
| 4 | `MULTIPLE_CHOICE_MULTIPLE` | ✅ 3–5 (2+ correct) | `{}` | `{}` | `[]` | `[]` | MultiCheckboxCard |
| 5 | `MULTIPLE_CHOICE_SINGLE_IMAGE` | ✅ 3–5 | `{}` | `{}` | `[]` | `[]` | QuestionCard (radio) |
| 6 | `CLASSIFICATION` | ✅ categories | `{}` | ✅ `class-q{idx}` | `[]` | `[]` | QuestionCard (radio) |
| 7 | `SHORT_ANSWER` | `[]` | `{}` | `{}` | `[]` | ✅ strings | SummaryCompletionCard |
| 8 | `SUMMARY_COMPLETION` | `[]` | ✅ `{"0":[...], "1":[...]}` | `{}` | `[]` | `[]` | SummaryCompletionCard |
| 9 | `TABLE_COMPLETION` | `[]` | ✅ indexed | `{}` | `[]` | `[]` | SummaryCompletionCard |
| 10 | `NOTE_COMPLETION` | `[]` | ✅ indexed | `{}` | `[]` | `[]` | SummaryCompletionCard |
| 11 | `FORM_COMPLETION` | `[]` | ✅ indexed | `{}` | `[]` | `[]` | SummaryCompletionCard |
| 12 | `SENTENCE_COMPLETION` | `[]` | ✅ indexed | `{}` | `[]` | `[]` | SummaryCompletionCard |
| 13 | `DIAGRAM_LABEL` | `[]` | ✅ `{qIdx:[...]}` | `{}` | `[]` | `[]` | SummaryCompletionCard |
| 14 | `MAP_LABEL` | `[]` | ✅ `{qIdx:[...]}` | `{}` | `[]` | `[]` | SummaryCompletionCard |
| 15 | `MATCHING_HEADING` | ✅ all i–x headings | `{}` | ✅ `section-{letter}` | `[]` | `[]` | HeadingDropdown |
| 16 | `MATCHING_INFORMATION` | `[]` | `{}` | ✅ `info-q{idx}` | `[]` | `[]` | WordListCompletionCard or inline |
| 17 | `MATCHING_FEATURES` | `[]` | `{}` | ✅ `feature-q{idx}` | `[]` | `[]` | MatchingLetterCard |
| 18 | `MATCHING_ENDINGS` | `[]` | `{}` | ✅ `ending-q{idx}` | `[]` | `[]` | MatchingLetterCard |
| 19 | `FLOW_CHART` | `[]` | `{}` | `{}` | ✅ slug array | `[]` | FlowChartCard |

---

## PART 4 — THE 40 STRICT RULES (Full Consolidated List)

### SCHEMA RULES (JSON Schema Layer)

**SR-1 Empty collections, never null for answer fields**
```json
✅ "blankAcceptTexts": {},  "matchPairs": {},  "orderCorrects": [],  "options": []
❌ "blankAcceptTexts": null, "matchPairs": null
```

**SR-2 Blank marker — frontend regex is `/_{3,}/g`**
```
✅ _______  ____  ___
❌ ...   [blank]   (   )   __  (only 2 underscores)
```

**SR-3 blankAcceptTexts keys — zero-indexed strings**
```json
✅ {"0": ["answer"], "1": ["answer two"]}
❌ {"1": [...], "2": [...]}  (1-indexed — WRONG)
❌ {"blank-0": [...]}        (wrong key format)
```

**SR-4 matchPairs key patterns**
```
MATCHING_INFORMATION:  "info-q{idx}"
MATCHING_FEATURES:     "feature-q{idx}"    (value: ["Full Name", "LETTER"])
MATCHING_ENDINGS:      "ending-q{idx}"
MATCHING_HEADING:      "section-{letter}"  (letter = paragraph letter, e.g. "a", "b")
CLASSIFICATION:        "class-q{idx}"
MAP_LABEL:             "info-q{idx}"
```

**SR-5 promptMd MUST NOT have leading question number**
```
✅ "The Gulf Stream carries warm water northward."
❌ "1. The Gulf Stream carries warm water northward."
❌ "Question 14: The Gulf Stream..."
```
Frontend auto-renders: `{idx}. {promptMd}` — adding number = doubled display.

**SR-6 isCorrect count rules**
```
TFNG, YNNG, MCQ_SINGLE, MCQ_IMAGE, CLASSIFICATION → exactly 1 isCorrect=true
MCQ_MULTIPLE → 2 or more isCorrect=true
MATCHING_HEADING → exactly 1 isCorrect=true per question
All others → options=[] (no isCorrect needed)
```

**SR-7 Options minimum counts (invariants.py)**
```
TFNG / YNNG:       exactly 3 options
MCQ_SINGLE:        2–5 options (typically 4)
MCQ_MULTIPLE:      3–5 options
MATCHING_HEADING:  ≥ 5 options (full heading bank i–x)
```

**SR-8 Slug format**
```
Pattern: ^[a-z0-9]+(?:-[a-z0-9]+)*$
✅ "ielts-reading-a-new-ice-age"
❌ "IELTS Reading"  "ielts_reading"  "ielts-reading-"
```

**SR-9 Question sequence gap ≤ 5**
```python
gap = idx[i+1] - idx[i]
✅ Q1, Q2, Q3, Q4, Q5
✅ Q1, Q2, Q6  (gap=4)
❌ Q1, Q2, Q20 (gap=18 — INVALID)
```

**SR-10 TFNG options must be exactly `["TRUE","FALSE","NOT GIVEN"]`**
```json
✅ [{"contentMd": "TRUE"}, {"contentMd": "FALSE"}, {"contentMd": "NOT GIVEN"}]
❌ [{"contentMd": "True"}, {"contentMd": "False"}, {"contentMd": "Not Given"}]
```

**SR-11 YNNG options must be exactly `["YES","NO","NOT GIVEN"]`**
```json
✅ [{"contentMd": "YES"}, {"contentMd": "NO"}, {"contentMd": "NOT GIVEN"}]
```

**SR-12 MATCHING_INFORMATION: options always `[]`**
```json
"type": "MATCHING_INFORMATION", "options": []  ✅
"type": "MATCHING_INFORMATION", "options": [{"contentMd": "A. Para..."}]  ❌
```

**SR-13 MATCHING_ENDINGS: options always `[]`**

**SR-14 Completion types: blank count == blankAcceptTexts key count**
```
promptMd: "pays _______ per week for _______"  → 2 blanks
blankAcceptTexts: {"0": [...], "1": [...]}       → 2 keys  ✅
blankAcceptTexts: {"0": [...]}                   → 1 key   ❌
```

**SR-15 FLOW_CHART orderCorrects must be slug-format**
```
✅ ["warm-intake", "evaporator-dome", "turbine-hall"]
❌ ["Warm Intake", "Evaporator Dome"]
❌ ["warm_intake", "evaporator_dome"]
```

**SR-16 All UUIDs must be pre-generated RFC 4122**
```python
import uuid; str(uuid.uuid4())  # e.g. "3f7e1d2a-9c8b-4f5e-a6d7-8e9f0a1b2c3d"
```

**SR-17 Default status = `"DRAFT"`**; only set `"PUBLISHED"` after human review

**SR-18 Multiple answer variants — always provide case alternatives**
```json
"blankAcceptTexts": {"0": ["one-sixth", "One-Sixth", "one sixth", "1/6"]}
```

**SR-19 Optional words in answers — expand**
```
"(commemorative) coin" → ["coin", "commemorative coin"]
"colour // color"      → ["colour", "color"]
```

**SR-20 MATCHING_HEADING options format: `"i. Full heading title"`**
```json
{"contentMd": "vi. A contradiction — warming causes cooling"}
```
HeadingDropdown extracts: `"vi. ...".split(".")[0].trim()` → `"vi"` (the stored value)

### PASSAGE RULES (Pipeline Layer)

**SR-21 `passageMd` paragraph label format**
```markdown
✅ CORRECT:
**Paragraph A.**
First paragraph content starts here on new line...

**Paragraph B.**
Second paragraph content...

❌ WRONG:
A. Content (not bold, no "Paragraph")
**A** Content (missing dot)
**Paragraph A.** Content (must be on NEXT line)
```

**SR-22 Passage minimum length: ≥ 500 words for Reading sections**

**SR-23 `passageMd` must NOT contain embedded questions or statement lists**

**SR-24 `instructionsMd` question group header format**
```markdown
**Questions 1–6:**
The passage has eight paragraphs **A–H**.
Which paragraph contains the following information?
Write the correct letter **A–H** in boxes 1–6.

---

**Questions 7–9:**
Choose the correct letter **A**, **B**, **C** or **D**.
```

**SR-25 Section-level `instructionsMd` vs question-group `instructionMd`**
```
Section.instructionsMd  = overall section instructions (shown at top of section)
QuestionGroup.instructionMd = per-group instructions (shown BEFORE the first Q of each group)
Question.promptMd       = the question stem only (NOT the group instruction)
```

### FRONTEND-SPECIFIC RULES (UI Layer)

**SR-26 Option `id` must be a real UUID — it IS the answer value**
```
FE: choices[].value = opt.id (UUID)
Grader: selectedOptionId == option.Id
→ Empty/missing option id = ungradeable forever
```

**SR-27 MCQ option `contentMd` format for label stripping**
```
"A. The answer text"  → FE displays "The answer text" (strips "A. ")
"TRUE"                → FE displays "TRUE" (no prefix to strip)
"i. Heading title"    → FE displays "i. Heading title" (lowercase not stripped)
```

**SR-28 FLOW_CHART: `orderCorrects` slugs must match node labels via API mapping**
```json
"orderCorrects": ["warm-intake", "evaporator-dome", "turbine-hall"]
```
The API returns `flowChartNodes: [{key: "warm-intake", label: "Warm Intake"}]` — the `label` shown in FE is derived from `key` (snake-to-title conversion or explicit mapping by pipeline).

**SR-29 MATCHING_INFORMATION Word List mode — exact `promptMd` format required**
```markdown
Fill in blank from the word list:

The process begins with ___ and then ___[1].

**Word List:**
A. evaporation
B. condensation
C. precipitation
D. runoff
```
WordListCompletionCard regex: `RE_SPLIT_WORDLIST = /^([\s\S]*?)\n\s*\*\*Word List:\*\*\s*\n([\s\S]*)$/`  
Word choices parsed as: `^([A-Z])\s*(?:[.)\-:])\s*(.+)$`

**SR-30 `matching_paragraph` mode (MATCHING_INFORMATION without Word List)**
```
Input restricted to A–F ONLY (frontend: .replace(/[^A-F]/g, ""))
→ matchPairs answers must be A–F for paragraph matching
→ matchPairs answers can be A–J for feature/ending matching
```

**SR-31 SummaryCompletionCard instruction split**
```
Text before "answer sheet" in promptMd → rendered as grey instruction block
Text after "answer sheet"               → rendered inline with input blanks
```
If promptMd has no "answer sheet" keyword → entire text rendered as inline fill-in.

**SR-32 QuestionPanel group instruction rendering**
```typescript
map[grp.startIdx] = grp.instructionMd  // keyed by FIRST question idx of group
```
Group instruction is shown BEFORE the question with `idx == startIdx`. Do NOT duplicate it in `promptMd`.

**SR-33 PassageView paragraph label rendering**
```tsx
// PassageView.tsx contentComponents.p
const labelMatch = text.match(/^\s*\[([A-Z])\]\s*/)
```
PassageView detects `[A]`, `[B]` markers at paragraph start and renders them as marginal labels. However, the canonical format in `passageMd` is `**Paragraph A.**\n` — the FE transform normalizes this.

**SR-34 Audio player for Listening**
```typescript
// AttemptSection.audioUrl → rendered as <audio> in ListeningView
// Must be an absolute URL: "https://cdn.langfens.dev/audio/file.mp3"
```

**SR-35 MatchingLetterCard maxLength = 1, accepts A–J uppercase only**
```
MATCHING_FEATURES answers: A–J (10 persons/places max)
MATCHING_ENDINGS answers:  A–J (10 sentence endings max)
→ matchPairs values MUST be single uppercase letter in ["A","B","C","D","E","F","G","H","I","J"]
```

### DATA QUALITY RULES (Pipeline Layer)

**SR-36 `blankAcceptRegex` complements `blankAcceptTexts`**
```json
"blankAcceptTexts": {"0": ["one-sixth", "one sixth"]},
"blankAcceptRegex":  {"0": ["one.?sixth"]}
```
Backend `AnswerValidator` checks texts first, then falls back to regex.

**SR-37 `shortAnswerAcceptRegex` is optional but recommended**
```json
"shortAnswerAcceptTexts": ["renewable energy", "clean energy"],
"shortAnswerAcceptRegex": [".*renewable.*energy.*", "clean\\s+energy"]
```

**SR-38 JSON string escape for multi-line promptMd**
```json
✅ "promptMd": "Line one\\nLine two"   (escaped \\n in JSON)
✅ "promptMd": "Line one\nLine two"    (actual newline in JSON string — RFC 7159 valid)
❌ "promptMd": "Line one
Line two"  (raw newline — may break some parsers)
```

**SR-39 Failed validation → dead-letter file format**
```json
{
  "source_url": "https://example.com/ielts-test-1",
  "scraped_at": "2026-03-05T09:30:00Z",
  "validation_errors": ["options[0].id is empty", "blankAcceptTexts keys are 1-indexed"],
  "raw_question": { ... }
}
```
Save to: `/home/khoa/dataset_ielts/failed_validation/essay_<md5>.json`

**SR-40 Exam `status` defaults and lifecycle**
```
"DRAFT"     → crawled, not reviewed (default for ALL scraped data)
"PUBLISHED" → human-reviewed, production-ready (DO NOT set from scraper)
"ARCHIVED"  → deprecated (DO NOT set from scraper)
```

---

## PART 5 — THE "HOLY GRAIL" JSON TEMPLATE

A complete, schema-valid exam demonstrating all major types for one Reading section.

```json
{
  "schemaVersion": "1.0.0",
  "exams": [
    {
      "id": "ec95f0a9-952e-425a-83d4-5c2c22f958cc",
      "slug": "ielts-reading-thermohaline-circulation",
      "title": "IELTS Academic Reading — Thermohaline Circulation",
      "descriptionMd": "Full IELTS Academic Reading passage with 13 questions covering MCQ, TFNG, Matching Features, Summary Completion, and Flow Chart.",
      "category": "IELTS",
      "level": "B2",
      "status": "DRAFT",
      "durationMin": 20,
      "sections": [
        {
          "id": "08902d29-64b3-4e93-b6c5-e92ac384147e",
          "idx": 1,
          "title": "Reading Passage 1 — A New Ice Age",
          "audioUrl": null,
          "transcriptMd": null,
          "passageMd": "**Paragraph A.**\nWilliam Curry is a serious, sober climate scientist, not an art critic. But he has spent a lot of time perusing Emanuel Gottlieb Leutze's famous painting \"George Washington Crossing the Delaware\"...\n\n**Paragraph B.**\nBut it may again soon. And ice-choked scenes, similar to those immortalised by the 16th-century Flemish painter Pieter Brueghel the Elder, may also return to Europe...\n\n**Paragraph C.**\n\"It could happen in 10 years,\" says Terrence Joyce, who chairs the Woods Hole Physical Oceanography Department. \"Once it does, it can take hundreds of years to reverse.\"...\n\n**Paragraph D.**\nA drop of 5 to 10 degrees entails much more than simply bumping up the thermostat and carrying on...\n\n**Paragraph E.**\nThe reason for such huge effects is simple. A quick climate change wreaks far more disruption than a slow one...\n\n**Paragraph F.**\nPolitical changes since the last ice age could make survival far more difficult for the world's poor...\n\n**Paragraph G.**\nBut first things first. Isn't the earth actually warming? Indeed it is, says Joyce...\n\n**Paragraph H.**\nThe freshwater trend is major news in ocean-science circles. Bob Dickson, a British oceanographer who sounded an alarm at a February conference in Honolulu...\n\n**Paragraph I.**\nThe trend could cause a little ice age by subverting the northern penetration of Gulf Stream waters...\n\n**Paragraph J.**\nHaving given up its heat to the air, the now-cooler water becomes denser and sinks into the North Atlantic...",
          "instructionsMd": null,
          "questions": [
            {
              "id": "bd9aa6b8-9385-42f9-b741-954bc4111d01",
              "idx": 1,
              "type": "MULTIPLE_CHOICE_SINGLE",
              "skill": "READING",
              "difficulty": 2,
              "promptMd": "The writer uses the paintings in the first paragraph to illustrate",
              "explanationMd": "Answer B — the paintings show climate change evidence from the last two centuries.",
              "options": [
                { "id": "a1b2c3d4-0001-0001-0001-000000000001", "idx": 1, "contentMd": "A. possible future climate change", "isCorrect": false },
                { "id": "a1b2c3d4-0001-0001-0001-000000000002", "idx": 2, "contentMd": "B. climate change of the last two centuries", "isCorrect": true },
                { "id": "a1b2c3d4-0001-0001-0001-000000000003", "idx": 3, "contentMd": "C. the river no longer freezes in winter", "isCorrect": false },
                { "id": "a1b2c3d4-0001-0001-0001-000000000004", "idx": 4, "contentMd": "D. how Washington led his troops across the river", "isCorrect": false }
              ],
              "blankAcceptTexts": {}, "blankAcceptRegex": {},
              "matchPairs": {}, "orderCorrects": [],
              "shortAnswerAcceptTexts": [], "shortAnswerAcceptRegex": []
            },
            {
              "id": "bd9aa6b8-9385-42f9-b741-954bc4111d02",
              "idx": 2,
              "type": "MULTIPLE_CHOICE_MULTIPLE",
              "skill": "READING",
              "difficulty": 3,
              "promptMd": "Which TWO consequences of abrupt climate change are mentioned in the passage?",
              "explanationMd": "Answers A and C — agricultural losses and difficulty of migration for the poor.",
              "options": [
                { "id": "a1b2c3d4-0002-0002-0002-000000000001", "idx": 1, "contentMd": "A. Dramatic falls in agricultural output", "isCorrect": true },
                { "id": "a1b2c3d4-0002-0002-0002-000000000002", "idx": 2, "contentMd": "B. Melting of all polar ice caps", "isCorrect": false },
                { "id": "a1b2c3d4-0002-0002-0002-000000000003", "idx": 3, "contentMd": "C. Difficulty of survival for the world's poor", "isCorrect": true },
                { "id": "a1b2c3d4-0002-0002-0002-000000000004", "idx": 4, "contentMd": "D. Increased volcanic activity", "isCorrect": false },
                { "id": "a1b2c3d4-0002-0002-0002-000000000005", "idx": 5, "contentMd": "E. Stronger hurricanes in Europe", "isCorrect": false }
              ],
              "blankAcceptTexts": {}, "blankAcceptRegex": {},
              "matchPairs": {}, "orderCorrects": [],
              "shortAnswerAcceptTexts": [], "shortAnswerAcceptRegex": []
            },
            {
              "id": "bd9aa6b8-9385-42f9-b741-954bc4111d03",
              "idx": 3,
              "type": "TRUE_FALSE_NOT_GIVEN",
              "skill": "READING",
              "difficulty": 2,
              "promptMd": "The Gulf Stream has already stopped flowing northward.",
              "explanationMd": "NOT GIVEN — the passage discusses the risk but not a current stoppage.",
              "options": [
                { "id": "a1b2c3d4-0003-0003-0003-000000000001", "idx": 1, "contentMd": "TRUE", "isCorrect": false },
                { "id": "a1b2c3d4-0003-0003-0003-000000000002", "idx": 2, "contentMd": "FALSE", "isCorrect": false },
                { "id": "a1b2c3d4-0003-0003-0003-000000000003", "idx": 3, "contentMd": "NOT GIVEN", "isCorrect": true }
              ],
              "blankAcceptTexts": {}, "blankAcceptRegex": {},
              "matchPairs": {}, "orderCorrects": [],
              "shortAnswerAcceptTexts": [], "shortAnswerAcceptRegex": []
            },
            {
              "id": "bd9aa6b8-9385-42f9-b741-954bc4111d04",
              "idx": 4,
              "type": "YES_NO_NOT_GIVEN",
              "skill": "READING",
              "difficulty": 2,
              "promptMd": "The writer agrees that migration is still a viable option for the world's poor.",
              "explanationMd": "NO — the writer says political borders have made migration impossible.",
              "options": [
                { "id": "a1b2c3d4-0004-0004-0004-000000000001", "idx": 1, "contentMd": "YES", "isCorrect": false },
                { "id": "a1b2c3d4-0004-0004-0004-000000000002", "idx": 2, "contentMd": "NO", "isCorrect": true },
                { "id": "a1b2c3d4-0004-0004-0004-000000000003", "idx": 3, "contentMd": "NOT GIVEN", "isCorrect": false }
              ],
              "blankAcceptTexts": {}, "blankAcceptRegex": {},
              "matchPairs": {}, "orderCorrects": [],
              "shortAnswerAcceptTexts": [], "shortAnswerAcceptRegex": []
            },
            {
              "id": "bd9aa6b8-9385-42f9-b741-954bc4111d05",
              "idx": 5,
              "type": "MATCHING_HEADING",
              "skill": "READING",
              "difficulty": 2,
              "promptMd": "Choose the correct heading for **Paragraph G**.",
              "explanationMd": "Answer: vi — Paragraph G discusses the apparent contradiction of global warming causing a local cooling effect.",
              "options": [
                { "id": "a1b2c3d4-0005-0005-0005-000000000001", "idx": 1, "contentMd": "i. Historical evidence of frozen rivers", "isCorrect": false },
                { "id": "a1b2c3d4-0005-0005-0005-000000000002", "idx": 2, "contentMd": "ii. The threat to agricultural output", "isCorrect": false },
                { "id": "a1b2c3d4-0005-0005-0005-000000000003", "idx": 3, "contentMd": "iii. Why rapid change is more dangerous", "isCorrect": false },
                { "id": "a1b2c3d4-0005-0005-0005-000000000004", "idx": 4, "contentMd": "iv. Effects on the world's poor", "isCorrect": false },
                { "id": "a1b2c3d4-0005-0005-0005-000000000005", "idx": 5, "contentMd": "v. The role of freshwater influx", "isCorrect": false },
                { "id": "a1b2c3d4-0005-0005-0005-000000000006", "idx": 6, "contentMd": "vi. A warming planet that could cause cooling", "isCorrect": true },
                { "id": "a1b2c3d4-0005-0005-0005-000000000007", "idx": 7, "contentMd": "vii. The deep-water conveyor belt", "isCorrect": false }
              ],
              "blankAcceptTexts": {}, "blankAcceptRegex": {},
              "matchPairs": { "section-g": ["vi", "vi. A warming planet that could cause cooling"] },
              "orderCorrects": [],
              "shortAnswerAcceptTexts": [], "shortAnswerAcceptRegex": []
            },
            {
              "id": "bd9aa6b8-9385-42f9-b741-954bc4111d06",
              "idx": 6,
              "type": "MATCHING_FEATURES",
              "skill": "READING",
              "difficulty": 2,
              "promptMd": "Match each statement with the correct scientist.\n**A.** William Curry\n**B.** Bob Dickson\n**C.** Terrence Joyce\n**D.** Scientists generally",
              "explanationMd": "Answer: C — Joyce expressed alarm that Americans haven't taken the threat seriously.",
              "options": [],
              "blankAcceptTexts": {}, "blankAcceptRegex": {},
              "matchPairs": { "feature-q6": ["Terrence Joyce", "C"] },
              "orderCorrects": [],
              "shortAnswerAcceptTexts": [], "shortAnswerAcceptRegex": []
            },
            {
              "id": "bd9aa6b8-9385-42f9-b741-954bc4111d07",
              "idx": 7,
              "type": "MATCHING_FEATURES",
              "skill": "READING",
              "difficulty": 2,
              "promptMd": "Match each statement with the correct scientist.\n**A.** William Curry\n**B.** Bob Dickson\n**C.** Terrence Joyce\n**D.** Scientists generally",
              "explanationMd": "Answer: B — Dickson described the Labrador Sea changes as the largest and most dramatic on record.",
              "options": [],
              "blankAcceptTexts": {}, "blankAcceptRegex": {},
              "matchPairs": { "feature-q7": ["Bob Dickson", "B"] },
              "orderCorrects": [],
              "shortAnswerAcceptTexts": [], "shortAnswerAcceptRegex": []
            },
            {
              "id": "bd9aa6b8-9385-42f9-b741-954bc4111d08",
              "idx": 8,
              "type": "MATCHING_INFORMATION",
              "skill": "READING",
              "difficulty": 2,
              "promptMd": "Which paragraph contains evidence that the current changes to the ocean are historically unprecedented?",
              "explanationMd": "Answer: H — Paragraph H describes Dickson's data showing the largest recorded changes.",
              "options": [],
              "blankAcceptTexts": {}, "blankAcceptRegex": {},
              "matchPairs": { "info-q8": ["H"] },
              "orderCorrects": [],
              "shortAnswerAcceptTexts": [], "shortAnswerAcceptRegex": []
            },
            {
              "id": "bd9aa6b8-9385-42f9-b741-954bc4111d09",
              "idx": 9,
              "type": "SUMMARY_COMPLETION",
              "skill": "READING",
              "difficulty": 2,
              "promptMd": "Complete the summary. Write **NO MORE THAN THREE WORDS** from the passage for each answer.\n\nWrite your answers in boxes 9–10 on your answer sheet.\n\nThe Gulf Stream carries _______ northward from the tropics. As it releases this energy to the atmosphere, the water _______ and sinks to the ocean floor.",
              "explanationMd": "0: warm water / heat  |  1: cools / becomes denser",
              "options": [],
              "blankAcceptTexts": {
                "0": ["warm water", "heat", "thermal energy", "Warm Water"],
                "1": ["cools", "becomes denser", "cools down"]
              },
              "blankAcceptRegex": {
                "0": ["warm\\s+water|heat|thermal\\s+energy"],
                "1": ["cools?|becomes?\\s+denser"]
              },
              "matchPairs": {}, "orderCorrects": [],
              "shortAnswerAcceptTexts": [], "shortAnswerAcceptRegex": []
            },
            {
              "id": "bd9aa6b8-9385-42f9-b741-954bc4111d10",
              "idx": 10,
              "type": "NOTE_COMPLETION",
              "skill": "READING",
              "difficulty": 2,
              "promptMd": "Complete the notes. Write **NO MORE THAN TWO WORDS** for each answer.\n\n**Scientists' warnings:**\n- Joyce: ice age could begin in _______ years\n- Dickson: freshwater influx is _______",
              "explanationMd": "0: 10  |  1: accelerating / increasing",
              "options": [],
              "blankAcceptTexts": {
                "0": ["10", "ten"],
                "1": ["accelerating", "increasing", "unprecedented"]
              },
              "blankAcceptRegex": {
                "0": ["^10$|^ten$"],
                "1": ["accelerat|increas|unprecedented"]
              },
              "matchPairs": {}, "orderCorrects": [],
              "shortAnswerAcceptTexts": [], "shortAnswerAcceptRegex": []
            },
            {
              "id": "bd9aa6b8-9385-42f9-b741-954bc4111d11",
              "idx": 11,
              "type": "SHORT_ANSWER",
              "skill": "READING",
              "difficulty": 2,
              "promptMd": "What do Boston and Rome have in common according to the passage? _______",
              "explanationMd": "Answer: They are at the same latitude.",
              "options": [],
              "blankAcceptTexts": {}, "blankAcceptRegex": {},
              "matchPairs": {}, "orderCorrects": [],
              "shortAnswerAcceptTexts": ["same latitude", "latitude", "the same latitude"],
              "shortAnswerAcceptRegex": ["same\\s+latitude|lati?tude"]
            },
            {
              "id": "bd9aa6b8-9385-42f9-b741-954bc4111d12",
              "idx": 12,
              "type": "FLOW_CHART",
              "skill": "READING",
              "difficulty": 3,
              "promptMd": "Arrange the stages of thermohaline circulation in the correct order. Enter position numbers 1–5 next to each stage.",
              "explanationMd": "Correct order: gulf-stream-flows-north → heat-released-to-air → water-cools-sinks → deep-flow-southward → return-to-surface",
              "options": [],
              "blankAcceptTexts": {}, "blankAcceptRegex": {},
              "matchPairs": {},
              "orderCorrects": [
                "gulf-stream-flows-north",
                "heat-released-to-air",
                "water-cools-sinks",
                "deep-flow-southward",
                "return-to-surface"
              ],
              "shortAnswerAcceptTexts": [], "shortAnswerAcceptRegex": []
            },
            {
              "id": "bd9aa6b8-9385-42f9-b741-954bc4111d13",
              "idx": 13,
              "type": "CLASSIFICATION",
              "skill": "READING",
              "difficulty": 2,
              "promptMd": "Classify this statement: 'The ocean change is the largest and most dramatic in recorded history.'",
              "explanationMd": "Answer: B — This is Bob Dickson's statement reported in Paragraph H.",
              "options": [
                { "id": "a1b2c3d4-0013-0013-0013-000000000001", "idx": 1, "contentMd": "A. William Curry", "isCorrect": false },
                { "id": "a1b2c3d4-0013-0013-0013-000000000002", "idx": 2, "contentMd": "B. Bob Dickson", "isCorrect": true },
                { "id": "a1b2c3d4-0013-0013-0013-000000000003", "idx": 3, "contentMd": "C. Terrence Joyce", "isCorrect": false }
              ],
              "blankAcceptTexts": {}, "blankAcceptRegex": {},
              "matchPairs": { "class-q13": ["B"] },
              "orderCorrects": [],
              "shortAnswerAcceptTexts": [], "shortAnswerAcceptRegex": []
            }
          ]
        }
      ]
    }
  ]
}
```

---

## PART 6 — ALL 19 TYPE SNIPPETS (Minimal Valid Examples)

### `TRUE_FALSE_NOT_GIVEN`
```json
{
  "type": "TRUE_FALSE_NOT_GIVEN", "skill": "READING",
  "promptMd": "The Gulf Stream also warms North America.",
  "options": [
    {"id": "UUID-1", "idx": 1, "contentMd": "TRUE", "isCorrect": true},
    {"id": "UUID-2", "idx": 2, "contentMd": "FALSE", "isCorrect": false},
    {"id": "UUID-3", "idx": 3, "contentMd": "NOT GIVEN", "isCorrect": false}
  ],
  "blankAcceptTexts": {}, "blankAcceptRegex": {}, "matchPairs": {},
  "orderCorrects": [], "shortAnswerAcceptTexts": [], "shortAnswerAcceptRegex": []
}
```

### `YES_NO_NOT_GIVEN`
```json
{
  "type": "YES_NO_NOT_GIVEN", "skill": "READING",
  "promptMd": "The writer believes scientists should do more research.",
  "options": [
    {"id": "UUID-1", "idx": 1, "contentMd": "YES", "isCorrect": false},
    {"id": "UUID-2", "idx": 2, "contentMd": "NO", "isCorrect": false},
    {"id": "UUID-3", "idx": 3, "contentMd": "NOT GIVEN", "isCorrect": true}
  ],
  "blankAcceptTexts": {}, "blankAcceptRegex": {}, "matchPairs": {},
  "orderCorrects": [], "shortAnswerAcceptTexts": [], "shortAnswerAcceptRegex": []
}
```

### `MULTIPLE_CHOICE_SINGLE`
```json
{
  "type": "MULTIPLE_CHOICE_SINGLE", "skill": "READING",
  "promptMd": "What is the main purpose of the passage?",
  "options": [
    {"id": "UUID-1", "idx": 1, "contentMd": "A. To describe the history of oceanography", "isCorrect": false},
    {"id": "UUID-2", "idx": 2, "contentMd": "B. To warn about a potential new ice age", "isCorrect": true},
    {"id": "UUID-3", "idx": 3, "contentMd": "C. To compare European and American climates", "isCorrect": false},
    {"id": "UUID-4", "idx": 4, "contentMd": "D. To argue for reducing carbon emissions", "isCorrect": false}
  ],
  "blankAcceptTexts": {}, "blankAcceptRegex": {}, "matchPairs": {},
  "orderCorrects": [], "shortAnswerAcceptTexts": [], "shortAnswerAcceptRegex": []
}
```

### `MULTIPLE_CHOICE_MULTIPLE`
```json
{
  "type": "MULTIPLE_CHOICE_MULTIPLE", "skill": "READING",
  "promptMd": "Which TWO of the following are mentioned as consequences of climate change?",
  "options": [
    {"id": "UUID-1", "idx": 1, "contentMd": "A. Reduced crop yields", "isCorrect": true},
    {"id": "UUID-2", "idx": 2, "contentMd": "B. Rising sea levels only", "isCorrect": false},
    {"id": "UUID-3", "idx": 3, "contentMd": "C. Disruption to water supplies", "isCorrect": true},
    {"id": "UUID-4", "idx": 4, "contentMd": "D. Increased earthquakes", "isCorrect": false},
    {"id": "UUID-5", "idx": 5, "contentMd": "E. A drop in tourism", "isCorrect": false}
  ],
  "blankAcceptTexts": {}, "blankAcceptRegex": {}, "matchPairs": {},
  "orderCorrects": [], "shortAnswerAcceptTexts": [], "shortAnswerAcceptRegex": []
}
```

### `MULTIPLE_CHOICE_SINGLE_IMAGE`
```json
{
  "type": "MULTIPLE_CHOICE_SINGLE_IMAGE", "skill": "READING",
  "promptMd": "Which diagram correctly shows the thermohaline circulation?",
  "options": [
    {"id": "UUID-1", "idx": 1, "contentMd": "A. ![Diagram A](https://cdn.langfens.dev/img/thermo-a.png)", "isCorrect": false},
    {"id": "UUID-2", "idx": 2, "contentMd": "B. ![Diagram B](https://cdn.langfens.dev/img/thermo-b.png)", "isCorrect": true},
    {"id": "UUID-3", "idx": 3, "contentMd": "C. ![Diagram C](https://cdn.langfens.dev/img/thermo-c.png)", "isCorrect": false}
  ],
  "blankAcceptTexts": {}, "blankAcceptRegex": {}, "matchPairs": {},
  "orderCorrects": [], "shortAnswerAcceptTexts": [], "shortAnswerAcceptRegex": []
}
```

### `CLASSIFICATION`
```json
{
  "type": "CLASSIFICATION", "skill": "READING",
  "promptMd": "Classify this statement: 'The event could happen within a decade.'",
  "options": [
    {"id": "UUID-1", "idx": 1, "contentMd": "A. William Curry", "isCorrect": false},
    {"id": "UUID-2", "idx": 2, "contentMd": "B. Terrence Joyce", "isCorrect": true},
    {"id": "UUID-3", "idx": 3, "contentMd": "C. Bob Dickson", "isCorrect": false}
  ],
  "blankAcceptTexts": {}, "blankAcceptRegex": {},
  "matchPairs": {"class-q20": ["B"]},
  "orderCorrects": [], "shortAnswerAcceptTexts": [], "shortAnswerAcceptRegex": []
}
```

### `SHORT_ANSWER`
```json
{
  "type": "SHORT_ANSWER", "skill": "READING",
  "promptMd": "What is the name of the current that carries warm water from the tropics? _______",
  "options": [],
  "blankAcceptTexts": {}, "blankAcceptRegex": {}, "matchPairs": {},
  "orderCorrects": [],
  "shortAnswerAcceptTexts": ["Gulf Stream", "gulf stream", "the Gulf Stream"],
  "shortAnswerAcceptRegex": ["gulf\\s+stream"]
}
```

### `SUMMARY_COMPLETION`
```json
{
  "type": "SUMMARY_COMPLETION", "skill": "READING",
  "promptMd": "Complete the summary. Write **NO MORE THAN TWO WORDS**.\n\nWrite your answers on your answer sheet.\n\nThe thermohaline circulation moves heat from _______ to the North Atlantic, where the water _______ and descends.",
  "options": [],
  "blankAcceptTexts": {
    "0": ["the tropics", "tropical regions", "the equator"],
    "1": ["cools", "becomes cooler", "loses heat"]
  },
  "blankAcceptRegex": {"0": ["tropic|equator"], "1": ["cool|loses?\\s+heat"]},
  "matchPairs": {}, "orderCorrects": [],
  "shortAnswerAcceptTexts": [], "shortAnswerAcceptRegex": []
}
```

### `TABLE_COMPLETION`
```json
{
  "type": "TABLE_COMPLETION", "skill": "READING",
  "promptMd": "Complete the table. Write **ONE WORD** for each answer.\n\n| Scientist | Main claim |\n|-----------|------------|\n| Terrence Joyce | Could take _______ of years to reverse |\n| Bob Dickson | Changes in Labrador Sea are _______ |",
  "options": [],
  "blankAcceptTexts": {
    "0": ["hundreds", "centuries"],
    "1": ["unprecedented", "dramatic", "largest"]
  },
  "blankAcceptRegex": {"0": ["hundred|centur"], "1": ["unprecedented|dramatic|largest"]},
  "matchPairs": {}, "orderCorrects": [],
  "shortAnswerAcceptTexts": [], "shortAnswerAcceptRegex": []
}
```

### `NOTE_COMPLETION`
```json
{
  "type": "NOTE_COMPLETION", "skill": "LISTENING",
  "promptMd": "Complete the notes. Write **NO MORE THAN TWO WORDS**.\n\n**Study group meeting:**\n- Date: _______ afternoon\n- Location: _______\n- Topic: climate change",
  "options": [],
  "blankAcceptTexts": {
    "0": ["Tuesday", "Wednesday", "Thursday"],
    "1": ["the library", "Room 204", "Conference Room A"]
  },
  "blankAcceptRegex": {},
  "matchPairs": {}, "orderCorrects": [],
  "shortAnswerAcceptTexts": [], "shortAnswerAcceptRegex": []
}
```

### `FORM_COMPLETION`
```json
{
  "type": "FORM_COMPLETION", "skill": "LISTENING",
  "promptMd": "Complete the form. Write **NO MORE THAN THREE WORDS AND/OR A NUMBER**.\n\n**Booking Form**\n- Customer name: Sarah _______\n- Phone: _______\n- Date required: 14th _______",
  "options": [],
  "blankAcceptTexts": {
    "0": ["Johnson", "Thomson"],
    "1": ["07700 900123", "07700900123"],
    "2": ["March", "February"]
  },
  "blankAcceptRegex": {"1": ["07700\\s*900123"]},
  "matchPairs": {}, "orderCorrects": [],
  "shortAnswerAcceptTexts": [], "shortAnswerAcceptRegex": []
}
```

### `SENTENCE_COMPLETION`
```json
{
  "type": "SENTENCE_COMPLETION", "skill": "READING",
  "promptMd": "Complete the sentence. Choose **NO MORE THAN TWO WORDS** from the passage.\n\nThe freshwater entering the North Atlantic is making it less _______.",
  "options": [],
  "blankAcceptTexts": {"0": ["salty", "saline", "dense"]},
  "blankAcceptRegex": {"0": ["salt|salin|dense"]},
  "matchPairs": {}, "orderCorrects": [],
  "shortAnswerAcceptTexts": [], "shortAnswerAcceptRegex": []
}
```

### `DIAGRAM_LABEL`
```json
{
  "type": "DIAGRAM_LABEL", "skill": "READING",
  "promptMd": "Label the diagram. Write **NO MORE THAN TWO WORDS** from the passage for each label.\n\n![Ocean circulation diagram](https://cdn.langfens.dev/img/circulation.png)\n\n28. _______\n29. _______\n30. _______",
  "options": [],
  "blankAcceptTexts": {
    "28": ["Gulf Stream", "gulf stream"],
    "29": ["deep water", "cold water", "deep cold water"],
    "30": ["North Atlantic", "North Atlantic Ocean"]
  },
  "blankAcceptRegex": {"28": ["gulf\\s+stream"]},
  "matchPairs": {}, "orderCorrects": [],
  "shortAnswerAcceptTexts": [], "shortAnswerAcceptRegex": []
}
```

### `MAP_LABEL`
```json
{
  "type": "MAP_LABEL", "skill": "READING",
  "promptMd": "Label the map. Write the correct letter **A–H** in boxes 31–32.\n\n![Ocean currents map](https://cdn.langfens.dev/img/ocean-map.png)\n\n31. Labrador Sea: _______\n32. Gulf Stream path: _______",
  "options": [],
  "blankAcceptTexts": {
    "31": ["C"],
    "32": ["A"]
  },
  "blankAcceptRegex": {},
  "matchPairs": {}, "orderCorrects": [],
  "shortAnswerAcceptTexts": [], "shortAnswerAcceptRegex": []
}
```

### `MATCHING_HEADING`
```json
{
  "type": "MATCHING_HEADING", "skill": "READING",
  "promptMd": "Choose the correct heading for **Paragraph D**.",
  "options": [
    {"id": "UUID-1", "idx": 1, "contentMd": "i. Historical painting evidence", "isCorrect": false},
    {"id": "UUID-2", "idx": 2, "contentMd": "ii. The warming paradox explained", "isCorrect": false},
    {"id": "UUID-3", "idx": 3, "contentMd": "iii. Economic consequences of cooling", "isCorrect": false},
    {"id": "UUID-4", "idx": 4, "contentMd": "iv. The full impact of a temperature drop", "isCorrect": true},
    {"id": "UUID-5", "idx": 5, "contentMd": "v. The role of fresh water", "isCorrect": false},
    {"id": "UUID-6", "idx": 6, "contentMd": "vi. Survival strategies of the poor", "isCorrect": false}
  ],
  "blankAcceptTexts": {}, "blankAcceptRegex": {},
  "matchPairs": {"section-d": ["iv", "iv. The full impact of a temperature drop"]},
  "orderCorrects": [],
  "shortAnswerAcceptTexts": [], "shortAnswerAcceptRegex": []
}
```

### `MATCHING_INFORMATION` (paragraph mode — no Word List)
```json
{
  "type": "MATCHING_INFORMATION", "skill": "READING",
  "promptMd": "Which paragraph describes the speed at which climate change could become irreversible?",
  "options": [],
  "blankAcceptTexts": {}, "blankAcceptRegex": {},
  "matchPairs": {"info-q35": ["C"]},
  "orderCorrects": [],
  "shortAnswerAcceptTexts": [], "shortAnswerAcceptRegex": []
}
```

### `MATCHING_INFORMATION` (Word List mode)
```json
{
  "type": "MATCHING_INFORMATION", "skill": "READING",
  "promptMd": "Fill in blank from the word list:\n\nThe ocean acts as a giant ___ system, absorbing ___ and releasing it slowly.\n\n**Word List:**\nA. carbon dioxide\nB. heat storage\nC. temperature\nD. heat\nE. salinity",
  "options": [],
  "blankAcceptTexts": {}, "blankAcceptRegex": {},
  "matchPairs": {"info-q36": ["B"], "info-q37": ["D"]},
  "orderCorrects": [],
  "shortAnswerAcceptTexts": [], "shortAnswerAcceptRegex": []
}
```

### `MATCHING_FEATURES`
```json
{
  "type": "MATCHING_FEATURES", "skill": "READING",
  "promptMd": "Match each statement to the correct scientist.\n**A.** William Curry\n**B.** Bob Dickson\n**C.** Terrence Joyce\n**D.** Scientists generally",
  "options": [],
  "blankAcceptTexts": {}, "blankAcceptRegex": {},
  "matchPairs": {"feature-q38": ["William Curry", "A"]},
  "orderCorrects": [],
  "shortAnswerAcceptTexts": [], "shortAnswerAcceptRegex": []
}
```

### `MATCHING_ENDINGS`
```json
{
  "type": "MATCHING_ENDINGS", "skill": "READING",
  "promptMd": "Match the sentence beginning with the correct ending.\n\nThe Gulf Stream flows northward because...",
  "options": [],
  "blankAcceptTexts": {}, "blankAcceptRegex": {},
  "matchPairs": {"ending-q39": ["B"]},
  "orderCorrects": [],
  "shortAnswerAcceptTexts": [], "shortAnswerAcceptRegex": []
}
```

### `FLOW_CHART`
```json
{
  "type": "FLOW_CHART", "skill": "READING",
  "promptMd": "Number the stages of thermohaline circulation from 1 (first) to 5 (last).",
  "options": [],
  "blankAcceptTexts": {}, "blankAcceptRegex": {}, "matchPairs": {},
  "orderCorrects": [
    "gulf-stream-flows-north",
    "heat-released-to-atmosphere",
    "water-density-increases",
    "water-sinks-to-ocean-floor",
    "deep-water-returns-southward"
  ],
  "shortAnswerAcceptTexts": [], "shortAnswerAcceptRegex": []
}
```

---

## PART 7 — VALIDATION CHECKLIST

Run this against every file before committing to the dataset.

```
ROOT OBJECT:
[ ] schemaVersion = "1.0.0"
[ ] exams[] is non-empty array

EXAM:
[ ] id = valid UUID v4
[ ] slug matches ^[a-z0-9]+(?:-[a-z0-9]+)*$ (3-128 chars)
[ ] category ∈ {IELTS, TOEIC, VSTEP, PLACEMENT}
[ ] level ∈ {A1, A2, B1, B2, C1, C2}
[ ] durationMin ≥ 1
[ ] status = "DRAFT" (not PUBLISHED from scraper)

SECTION:
[ ] id = valid UUID v4
[ ] idx ≥ 1 (1-based)
[ ] title not empty
[ ] passageMd populated for Reading sections (≥ 500 words)
[ ] audioUrl populated for Listening sections
[ ] passageMd paragraphs use **Paragraph X.** format on own line

QUESTION:
[ ] id = valid UUID v4
[ ] idx 1–50
[ ] type ∈ 19 valid values (use scripts/crawler/exam-import.schema.json)
[ ] skill ∈ {READING, LISTENING, WRITING, SPEAKING}
[ ] difficulty ≥ 1
[ ] promptMd not empty, NO leading number
[ ] options not null ([] if not needed)
[ ] blankAcceptTexts not null ({} if not needed)
[ ] blankAcceptRegex not null ({} if not needed)
[ ] matchPairs not null ({} if not needed)
[ ] orderCorrects not null ([] if not needed)
[ ] shortAnswerAcceptTexts not null ([] if not needed)
[ ] shortAnswerAcceptRegex not null ([] if not needed)

OPTION:
[ ] id = valid UUID v4 (CRITICAL — used as answer value by FE)
[ ] idx ≥ 1
[ ] contentMd not empty

PER TYPE:
[ ] TFNG: 3 options exactly: TRUE / FALSE / NOT GIVEN
[ ] YNNG: 3 options exactly: YES / NO / NOT GIVEN
[ ] MCQ_SINGLE: 3–5 options, exactly 1 isCorrect=true
[ ] MCQ_MULTIPLE: 3–5 options, 2+ isCorrect=true
[ ] COMPLETION types: options=[], promptMd has _{3,} matches blankAcceptTexts key count
[ ] SHORT_ANSWER: options=[], shortAnswerAcceptTexts non-empty
[ ] MATCHING_HEADING: ≥5 options in "i. text" format, matchPairs has "section-{x}"
[ ] MATCHING_INFO/FEATURES/ENDINGS: options=[], matchPairs non-empty, values A–J
[ ] FLOW_CHART: options=[], orderCorrects has slug-format items
[ ] CLASSIFICATION: options (categories), matchPairs has "class-q{idx}"
```

---

## PART 8 — DATA CONTRACT MANDATE

> **"Any scraped data MUST conform exactly to this schema. Compliance is enforced at THREE levels:**
>
> **Level 1 — Structural (JSON Schema):** All required fields present, correct types, valid enums.  
> **Level 2 — Semantic (Grader contracts):** Answer keys in correct format, blank counts match, answer variants provided.  
> **Level 3 — Rendering (Frontend contracts):** Option `id` is a UUID, `contentMd` format matches component expectations, `flowChartNodes` derivable from `orderCorrects`, heading options have roman numeral prefix with dot.
>
> **If a scraped question fails ANY level:**
> - Move to `/home/khoa/dataset_ielts/failed_validation/<md5_of_source_url>.json`
> - Attach `source_url`, `scraped_at` timestamp, and `validation_errors[]`
> - Do NOT include in the main import batch
>
> **The scraper MUST generate UUIDs** — never leave `id` fields as empty string or sequential integer."

---

*Document location: `/home/khoa/dataset_ielts/schema/LANGFENS_STRICT_IMPORT_SCHEMA.md`*  
*Authoritative JSON Schema: `/home/khoa/Projects/Project_Langfens_Microservice/scripts/crawler/exam-import.schema.json`*  
*Frontend source: `/home/khoa/Projects/langfens-fe-app/src/lib/mapApiQuestionToUi.ts`*
