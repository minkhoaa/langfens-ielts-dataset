#!/usr/bin/env python3
"""
generate_report.py — Tổng hợp tất cả audit outputs → AUDIT_REPORT.md
Chạy SAU KHI đã chạy xong 4 audit scripts.
"""

import json
from datetime import datetime
from pathlib import Path

OUTPUT_DIR = Path(__file__).parent / "output"
REPORT_FILE = OUTPUT_DIR / "AUDIT_REPORT.md"


def load_json(filename):
    path = OUTPUT_DIR / filename
    if not path.exists():
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def status_icon(status):
    return {"READY": "✅", "PARTIAL": "⚠️", "NOT READY": "❌"}.get(status, "?")


def generate_report():
    essays = load_json("essays_audit.json")
    hf = load_json("hf_datasets_audit.json")
    tests = load_json("tests_audit.json")
    ft = load_json("finetune_readiness.json")

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = []

    lines.append(f"# Langfens Phase 2 — Dataset Audit Report")
    lines.append(f"**Generated:** {now}\n")

    # ── Executive Summary ──────────────────────────────────────────────────────
    lines.append("## Executive Summary\n")

    if essays and ft:
        m1 = ft.get("M1_writing_comparative", {})
        m2 = ft.get("M2_speaking_roleplay", {})
        m3 = ft.get("M3_grammar_explainer", {})
        b7 = essays.get("band_7_plus", "?")
        b75 = essays.get("band_7_5_plus", "?")

        lines.append("| Module | Data Available | Target | Status |")
        lines.append("|--------|---------------|--------|--------|")
        lines.append(f"| M1 Writing Comparative | {m1.get('total_usable_pairs', '?'):,} pairs | {m1.get('target', 500)} | {status_icon(m1.get('status','?'))} {m1.get('status','?')} |")
        lines.append(f"| M2 Speaking Roleplay | {m2.get('total_usable_pairs', '?'):,} pairs | {m2.get('target', 500)} | {status_icon(m2.get('status','?'))} {m2.get('status','?')} |")
        lines.append(f"| M3 Grammar Explainer | {m3.get('total_usable_pairs', '?'):,} pairs | {m3.get('target', 300)} | {status_icon(m3.get('status','?'))} {m3.get('status','?')} |")
        lines.append(f"| Grammar Rules | 0 / 200 | 200 | ❌ NOT STARTED |")
        lines.append(f"| Roleplay Scenarios | 0 / 20 | 20 | ❌ NOT STARTED |")
        lines.append("")

    # ── Section 1: Essays ─────────────────────────────────────────────────────
    lines.append("## 1. essays_clean/ — Primary Essay Dataset\n")
    if essays:
        lines.append(f"- **Total files:** {essays['total_files']:,}")
        lines.append(f"- **Parse errors:** {essays['parse_errors']}")
        lines.append("")
        lines.append("### Band Score Distribution")
        lines.append("")
        lines.append("| Band | Count | % |")
        lines.append("|------|-------|---|")
        for band, cnt in sorted(essays.get("band_distribution", {}).items()):
            pct = round(cnt / essays["total_files"] * 100, 1)
            lines.append(f"| {band} | {cnt:,} | {pct}% |")
        lines.append("")
        lines.append(f"**Band 7.0+:** {essays['band_7_plus']:,} ({essays['band_7_plus']/essays['total_files']*100:.1f}%)")
        lines.append(f"**Band 7.5+:** {essays['band_7_5_plus']:,} ({essays['band_7_5_plus']/essays['total_files']*100:.1f}%)")
        lines.append(f"**Band 8.0+:** {essays['band_8_plus']:,} ({essays['band_8_plus']/essays['total_files']*100:.1f}%)")
        lines.append(f"**Band 9.0:** {essays['band_9']:,}")
        lines.append("")
        lines.append("### Quality")
        for k, v in essays.get("quality_tier", {}).items():
            lines.append(f"- quality_tier=`{k}`: {v:,} ({v/essays['total_files']*100:.1f}%)")
        for k, v in essays.get("task_type", {}).items():
            lines.append(f"- task_type=`{k}`: {v:,} ({v/essays['total_files']*100:.1f}%)")
        lines.append(f"- Criteria complete (all 4 bands): {essays['criteria_complete_count']:,} ({essays['criteria_complete_pct']}%)")
        lines.append(f"- Criteria feedback present: {essays['criteria_feedback_present']:,} ({essays['criteria_feedback_pct']}%)")
        wcs = essays.get("word_count_stats", {})
        if wcs:
            lines.append(f"- Word count: min={wcs['min']} | p50={wcs['p50']} | p90={wcs['p90']} | avg={wcs['avg']}")
        lines.append("")

        # RAG readiness
        rag = essays.get("rag_eligibility", {})
        target_met = essays["band_7_plus"] >= 5000
        lines.append(f"### RAG Embedding Readiness (M1 Writing)")
        lines.append(f"- Target: 5,000+ Band 7-9 essays")
        lines.append(f"- Available: {essays['band_7_plus']:,} Band 7+ essays")
        lines.append(f"- Status: {'✅ SUFFICIENT' if target_met else '⚠️ BELOW TARGET'}")
        lines.append("")
    else:
        lines.append("_Not yet run — execute `audit_essays.py` first_\n")

    # ── Section 2: HF Datasets ────────────────────────────────────────────────
    lines.append("## 2. hf_datasets/ — HuggingFace Datasets\n")
    if hf:
        lines.append(f"- **Total folders:** {hf['total_folders']}")
        lines.append(f"- **Total files:** {hf['total_files']:,}")
        lines.append("")

        missing = hf.get("missing_expected_datasets", [])
        if missing:
            lines.append("### ⚠️ Missing Expected Datasets")
            for m in missing:
                lines.append(f"- ❌ `{m}` (referenced in TIMELINE but not found)")
            lines.append("")

        s = hf.get("summary", {})
        lines.append("### Usability by Module")
        lines.append("")
        for module_key, label in [
            ("M1_writing_usable", "M1 Writing Comparative"),
            ("M2_speaking_usable", "M2 Speaking Roleplay"),
            ("M3_grammar_usable", "M3 Grammar Explainer"),
        ]:
            mod = s.get(module_key, {})
            lines.append(f"**{label}:** {mod.get('count', 0)} datasets, {mod.get('total_files', 0):,} files")
            for d in mod.get("datasets", []):
                lines.append(f"  - `{d}`")
        lines.append("")

        lines.append("### Dataset Inventory")
        lines.append("")
        lines.append("| Dataset | Files | Skill | Band% | Usability |")
        lines.append("|---------|-------|-------|-------|-----------|")
        for ds in hf.get("datasets", []):
            uses = ", ".join(ds["usability"])
            lines.append(f"| `{ds['folder'][:50]}` | {ds['file_count']:,} | {ds['skill']} | {ds['has_band_score_pct']}% | {uses} |")
        lines.append("")
    else:
        lines.append("_Not yet run — execute `audit_hf_datasets.py` first_\n")

    # ── Section 3: Tests ──────────────────────────────────────────────────────
    lines.append("## 3. tests/ — Practice Test Dataset\n")
    if tests:
        valid = tests.get("valid", {})
        junk = tests.get("junk", {})
        recrawl = tests.get("recrawl", {})

        lines.append(f"| Directory | Count | Notes |")
        lines.append(f"|-----------|-------|-------|")
        lines.append(f"| tests/valid/ | {valid.get('total_files', 0):,} | Validated, ready to use |")
        lines.append(f"| tests_junk/ | {junk.get('total_files', 0):,} | Unusable |")
        lines.append(f"| tests_needs_recrawl/ | {recrawl.get('total_files', 0):,} | Incomplete, needs re-fetch |")
        lines.append(f"| **TIMELINE expected** | **{valid.get('timeline_expected', 2592):,}** | Gap: {valid.get('gap', '?')} unvalidated |")
        lines.append("")
        lines.append(f"### ⚠️ Discrepancy: {valid.get('gap', '?')} tests not yet validated")
        lines.append(tests.get("explanation_of_discrepancy", ""))
        lines.append("")
        lines.append("### Skill Distribution (from questions)")
        for skill, cnt in sorted(valid.get("skill_distribution", {}).items()):
            lines.append(f"- {skill}: {cnt:,} questions")
        lines.append(f"\n**Total questions:** {valid.get('total_questions', 0):,} | **Avg/file:** {valid.get('avg_questions_per_file', 0)}")
        lines.append(f"**Question types covered:** {len(valid.get('covered_question_types', []))}/19")
        missing_qt = valid.get("missing_question_types", [])
        if missing_qt:
            lines.append(f"**Missing types:** {', '.join(missing_qt)}")
        lines.append("")
    else:
        lines.append("_Not yet run — execute `audit_tests.py` first_\n")

    # ── Section 4: Fine-tuning Readiness ──────────────────────────────────────
    lines.append("## 4. Fine-tuning Data Readiness\n")
    if ft:
        for module_key, label in [
            ("M1_writing_comparative", "M1 Writing Comparative"),
            ("M2_speaking_roleplay", "M2 Speaking Roleplay"),
            ("M3_grammar_explainer", "M3 Grammar Explainer"),
        ]:
            mod = ft.get(module_key, {})
            icon = status_icon(mod.get("status", "?"))
            lines.append(f"### {icon} {label}")
            lines.append(f"- **Usable pairs:** {mod.get('total_usable_pairs', '?'):,} / {mod.get('target', '?')} needed")
            lines.append(f"- **Status:** {mod.get('status', '?')}")
            lines.append(f"- **Note:** {mod.get('note', '')}")
            rec = mod.get("recommendation")
            if rec:
                lines.append(f"- **Recommendation:** {rec}")
            lines.append("")
    else:
        lines.append("_Not yet run — execute `audit_finetune_readiness.py` first_\n")

    # ── Section 5: Missing Content ────────────────────────────────────────────
    lines.append("## 5. Missing Content (Manual Tasks)\n")
    lines.append("| Item | Owner | Count | Deadline | Status |")
    lines.append("|------|-------|-------|----------|--------|")
    lines.append("| Grammar Rules (JSON) | Trong Khoi | 0 / 200 | Apr 3 (100) + Apr 24 (200) | ❌ NOT STARTED |")
    lines.append("| Roleplay Scenarios (JSON) | Trong Khoi | 0 / 20 | May 1 (10) + May 8 (20) | ❌ NOT STARTED |")
    lines.append("| Fine-tuning JSONL M1 | Minh Khoa | 0 / 500+ | Apr 6 | ❌ NOT STARTED |")
    lines.append("| Fine-tuning JSONL M2 | Minh Khoa | 0 / 500+ | Apr 20 | ❌ NOT STARTED |")
    lines.append("| Fine-tuning JSONL M3 | Minh Khoa | 0 / 300+ | Apr 13 | ❌ NOT STARTED |")
    lines.append("")

    # ── Section 6: Action Items ────────────────────────────────────────────────
    lines.append("## 6. Action Items\n")
    lines.append("### Immediate (Week 1-2)")
    lines.append("- [ ] Run this audit: `bash run_audit.sh`")
    lines.append("- [ ] Review Band 7-9 essay count from `essays_audit.json`")
    lines.append("- [ ] Share grammar_rule_schema.json with Trong Khoi")
    lines.append("- [ ] Share scenario_schema.json with Trong Khoi")
    lines.append("- [ ] Decide approach for M2 multi-turn training data")
    lines.append("")
    lines.append("### Week 2-3 (Data Pipeline)")
    lines.append("- [ ] Run `filter_and_embed.py` to load Band 7-9 essays into Qdrant")
    lines.append("- [ ] Prepare M1 fine-tuning JSONL (500+ pairs)")
    lines.append("- [ ] Trong Khoi: author 100 grammar rules in JSON format")
    lines.append("")
    lines.append("### Known Issues")
    lines.append("- ⚠️ 2 missing HF datasets (JackRong, vietnanh0802) — check if crawl failed")
    lines.append("- ⚠️ tests/valid gap: 1,991 tests not yet validated (junk/recrawl pool)")
    lines.append("- ⚠️ Speaking coherence dataset has negative band scores — filter before use")
    lines.append("- ❌ No grammar error/correction dataset — must create synthetic pairs")
    lines.append("")

    report_content = "\n".join(lines)
    REPORT_FILE.write_text(report_content, encoding="utf-8")
    print(f"\n✅ Report saved to: {REPORT_FILE}")
    return report_content


if __name__ == "__main__":
    generate_report()
