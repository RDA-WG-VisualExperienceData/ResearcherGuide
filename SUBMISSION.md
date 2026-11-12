# Preparing the journal version

The full guide is a Quarto website. The submission profile produces a concise
Word manuscript for author review. The source and outputs remain on the
submission branch until the authors approve a merge.

## Build

Use R 4.6.1 and the package versions in `renv.lock` (`renv::restore()` in a
separate project library). The successful build used Quarto 1.9.37. Arial and
Cairo are used for figures; Poppler is needed only to regenerate the published
PDF panel. Python with `lxml` supports DOCX packaging and layout; ReportLab and Poppler support the draw.io exports;
these utilities do not calculate research results.

```sh
quarto render _figures.qmd
quarto render _figures-exposure.qmd
python3 scripts/render-drawio.py assets/diagrams/*.drawio
quarto render --to html
DOCX_PYTHON=python3 bash scripts/render-submission.sh
```

Set `DOCX_PYTHON` to a prepared Python interpreter with `lxml` installed.
The system `python3` on the preparation machine did not contain that package;
the verified build used the bundled Codex Python environment.

For the verified installed-library build in Codex, commands were prefixed with
`RENV_CONFIG_AUTOLOADER_ENABLED=false`. This bypassed an unwritable renv bootstrap
lock in the sandbox. The lockfile records the installed versions used, but a
fresh remote package restoration was not repeated. Quarto's macOS Sass cache
required ordinary cache-write permission for HTML rendering.

## Source organization

- `index.qmd`: shared text, figures, metadata and format selection.
- `_includes/measurement-manuscript.qmd`: concise Word device-to-maintenance text.
- `_includes/analysis-online.qmd`: full executable online examples.
- `_includes/analysis-manuscript.qmd`: concise Word analysis and editable table.
- `_includes/declarations.qmd`: proposed contributions, COI, AI and availability.
- `_figures*.qmd`, `data/figures/`, `images/generated/`: reproducible R plots.
- `assets/diagrams/`, `scripts/render-drawio.py`: editable draw.io diagrams and deterministic exports.
- `supplements/field-study-checklist.qmd`: revised checklist, PDF and Word.
- `styles/` and `scripts/authors-block/`: cited styles and MeLiDos title page.

The hidden figure notebooks and supplement are excluded from the website's
render list. `manuscript/` and `_site/` are ignored. The legacy `_manuscript/`
directory is not an authoring source and was left untouched.

## Tracked changes and review

The frozen comparison baseline is the root manuscript at main commit
`e25939b554686a008cce08428a2cb8e877e62943`, rendered before revision. Its local
copy is in `manuscript/baseline/`. Supply another baseline DOCX as the first
argument to the build script when needed. Changed paragraphs and table rows
are marked as genuine OOXML revisions by `JZ/Codex`. The comparison includes
text, tables, images, links and native equations. It uses paragraph replacements
rather than word-level markup. Rejecting all changes restores baseline content,
not necessarily its original global theme or pagination.

After building, inspect the clean and redline documents in Word. Automated
accept/reject projections and independent reader checks accompany the local
package. PDF/page previews were inspected during preparation. Regenerate the
redline whenever the clean manuscript changes.

Microsoft Word opened the redline and recognized the revisions without a repair
prompt. Its native Accept All/Reject All check could not be completed because
the UI automation timed out. LibreOfficeDev 26.8 alpha retains an extra equation
after these commands, including with its own exported equation revisions.
Use the clean file as the authoritative current text and retain the frozen
baseline. Do not use LibreOffice's accepted/rejected copies as final manuscripts.

## Before submission

The local package contains the detailed journal assessment, evidence records
and review resolutions. A Review is the provisional best fit. The journal's
submission and About pages conflict over its length limit, and the fee table
and prose conflict over the APC. Obtain editorial confirmation. Confirm every
author's contributions, affiliations and competing interests, then archive the
approved revision and insert its version-specific DOI. The current documents
intentionally retain these author/editor actions. No journal submission,
publication, push or merge is part of this preparation.

## First author-review revision

The commented original `manuscript/research-guide.docx` is preserved. The current
reading copy is `manuscript/research-guide-review-round-1.docx`, with a separate
round-1 comparison and comment-resolution record. When another file is open for
author comments, render to a new output name to avoid overwriting it:

```sh
quarto render index.qmd --to docx --profile submission --output research-guide-review-round-1.docx
python3 scripts/word-layout.py manuscript/research-guide-review-round-1.docx
```

This revision's baseline was rebuilt from the exact pre-review source commit,
then checked against the earlier accepted-content projection. This avoids
formatting remnants from a previous redline being shown as new changes. Commands,
validation and current file hashes are in `manuscript/review-round-1/`.
