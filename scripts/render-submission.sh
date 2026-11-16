#!/usr/bin/env bash
# Render local author-review files; never submit, publish, or merge.
set -euo pipefail
cd "$(dirname "$0")/.."
docx_python="${DOCX_PYTHON:-python3}"
baseline="${1:-}"
if [[ -n "$baseline" && ! -f "$baseline" ]]; then
  printf 'Baseline not found: %s\n' "$baseline" >&2
  exit 1
fi
mkdir -p manuscript
quarto render index.qmd --to docx --profile submission
"$docx_python" scripts/word-layout.py manuscript/research-guide.docx
# The nested supplement project writes directly to ../manuscript.
quarto render supplements/field-study-checklist.qmd --to typst
quarto render supplements/field-study-checklist.qmd --to docx
if [[ -n "$baseline" ]]; then
  "$docx_python" scripts/track_changes.py "$baseline" \
    manuscript/research-guide.docx manuscript/research-guide-tracked-changes.docx \
    --author 'JZ/Codex' --alignment content --granularity word \
    --report manuscript/track-changes-validation.json
else
  printf 'Clean files rendered. Supply a clean baseline DOCX as argument 1 to generate tracked changes.\n'
fi
