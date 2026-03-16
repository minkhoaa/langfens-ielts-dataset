#!/usr/bin/env python3
"""Test that recovered files pass schema validation."""
import sys, json, subprocess, tempfile, uuid
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

ROOT = Path(__file__).parent.parent

def make_uuid():
    return str(uuid.uuid4())

def validate(data):
    tmp = Path(tempfile.mktemp(suffix='.json'))
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False))
    r = subprocess.run(
        [sys.executable, str(ROOT / 'schema' / 'validate_import.py'), str(tmp)],
        capture_output=True, text=True
    )
    tmp.unlink()
    return r.returncode, r.stdout[:500], r.stderr[:200]

# Load a real junk file and simulate the processing
from generate_answer_keys import is_placeholder_file, apply_short_answers

junk_dir = ROOT / 'tests_junk'
test_file = None
for f in junk_dir.glob('*.json'):
    d = json.loads(f.read_text())
    if is_placeholder_file(d):
        # Check it has English passage
        passage = ''
        for exam in d.get('exams', []):
            for section in exam.get('sections', []):
                p = section.get('passageMd', '')
                if p:
                    passage = p
                    break
        if not passage:
            continue
        non_ascii = sum(1 for c in passage if ord(c) > 127)
        if non_ascii / max(len(passage), 1) < 0.10:
            test_file = f
            data = d
            break

if test_file is None:
    print("ERROR: no English placeholder file found")
    sys.exit(1)

print(f"Test file: {test_file.name}")

# Simulate: fake all answers as "answered" with high confidence
fake_answers = []
for exam in data.get('exams', []):
    for section in exam.get('sections', []):
        qs = [q for q in section.get('questions', []) if q.get('type') == 'SHORT_ANSWER']
        for q in qs:
            fake_answers.append({'idx': q['idx'], 'answer': 'Britain', 'confidence': 'high'})

# Apply and clean
for exam in data.get('exams', []):
    for section in exam.get('sections', []):
        section['questions'] = apply_short_answers(section['questions'], fake_answers)

# Remove placeholders, re-index, drop empty sections
for exam in data.get('exams', []):
    kept_sections = []
    for section in exam.get('sections', []):
        cleaned = [
            q for q in section.get('questions', [])
            if not (q.get('shortAnswerAcceptTexts') == ['(answer)'] and
                    q.get('shortAnswerAcceptRegex') == ['.*'])
        ]
        if not cleaned:
            continue
        for new_idx, q in enumerate(cleaned, 1):
            q['idx'] = new_idx
        section['questions'] = cleaned
        kept_sections.append(section)
    exam['sections'] = kept_sections
data['exams'] = [e for e in data.get('exams', []) if e.get('sections')]

total_qs = sum(len(s.get('questions', [])) for e in data.get('exams', []) for s in e.get('sections', []))
print(f"Total questions after processing: {total_qs}")

if total_qs < 1:
    print("FAIL: 0 questions remain")
    sys.exit(1)

code, stdout, stderr = validate(data)
print(f"Validation returncode: {code}")
print(f"STDOUT:\n{stdout}")
if stderr:
    print(f"STDERR: {stderr}")

if code == 0:
    print("PASS: File validates successfully!")
else:
    print("FAIL: Validation errors found")
    sys.exit(1)
