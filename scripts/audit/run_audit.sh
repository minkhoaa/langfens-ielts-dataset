#!/bin/bash
# run_audit.sh — Chạy toàn bộ Phase 2 dataset audit
# Usage: bash scripts/audit/run_audit.sh
# Thời gian dự kiến: ~3-5 phút (41k essays scan)

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATASET_DIR="$(dirname "$(dirname "$SCRIPT_DIR")")"

echo "======================================"
echo "  Langfens Phase 2 — Dataset Audit"
echo "======================================"
echo "Dataset dir: $DATASET_DIR"
echo "Started: $(date)"
echo ""

mkdir -p "$SCRIPT_DIR/output"
cd "$DATASET_DIR"

echo "[1/5] Auditing essays_clean/ ..."
python3 "$SCRIPT_DIR/audit_essays.py"
echo ""

echo "[2/5] Auditing hf_datasets/ ..."
python3 "$SCRIPT_DIR/audit_hf_datasets.py"
echo ""

echo "[3/5] Auditing tests/valid/ ..."
python3 "$SCRIPT_DIR/audit_tests.py"
echo ""

echo "[4/5] Checking fine-tuning readiness ..."
python3 "$SCRIPT_DIR/audit_finetune_readiness.py"
echo ""

echo "[5/5] Generating combined report ..."
python3 "$SCRIPT_DIR/generate_report.py"
echo ""

echo "======================================"
echo "  AUDIT COMPLETE"
echo "======================================"
echo "Output files:"
ls -lh "$SCRIPT_DIR/output/"
echo ""
echo "Read the full report:"
echo "  cat $SCRIPT_DIR/output/AUDIT_REPORT.md"
echo ""
echo "Finished: $(date)"
