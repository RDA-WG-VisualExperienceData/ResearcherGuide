# Reproduce the current manuscript

The current Word file is `manuscript/research-guide.docx`. It incorporates the
coauthor comments and changes returned on 7 December 2026 and is ready for
author review. The folder also contains its PDF reading copy, the field-study
checklist, current numbered figure exports, and a source archive. Earlier drafts
and review intermediates were removed after approval of round 3 on
16 November 2026.

## Environment

Use R 4.6.1 and the package versions in `renv.lock`. Run `renv::restore()` in
a separate project library when setting up a new machine. The verified build
used Quarto 1.9.37, including its Pandoc and Typst tools. Arial and Cairo are
used for figures. Python with `lxml`, `pypdf` and ReportLab, plus Poppler,
supports document packaging, the published panel crop and diagram exports.
These utilities do not calculate scientific results.

The verified installed-library commands in Codex used
`RENV_CONFIG_AUTOLOADER_ENABLED=false` to bypass the legacy renv bootstrap's
unwritable sandbox lock. This does not restore or modify the lockfile. A fresh
remote package restoration was not repeated.

## Figures

Run these commands from the source directory:

```sh
quarto render _figures.qmd --to gfm
quarto render _figures-exposure.qmd --to gfm
quarto render _figures-exploratory.qmd --to gfm
python3 scripts/render-drawio.py assets/diagrams/*.drawio
python3 scripts/extract-metrics-panel.py
```

The R notebooks export the spectral/geometric reference, illustrative exposure
day and exploratory views. The draw.io files are editable sources for the
three conceptual diagrams. The last command crops the published metrics panel
from its included source PDF. The form-factor artwork is an attributed source
asset rather than a computed figure. The short LightLogR example is executed
during the Word build and produces Figure 7.

Current figure inputs, reference data, derived tables and recorded environments
are under `data/figures/`. Exploratory outputs use the stable
`data/figures/derived/exploratory/` directory. See that directory's parent
`README.md` for methods, provenance and source terms. Scientific calculations
remain in R. The exporters write to `images/generated/`.

## Manuscript and supplement

```sh
DOCX_PYTHON=python3 bash scripts/render-submission.sh
```

This rebuilds the clean Word manuscript and the checklist in Word and PDF.
It overwrites the current output files, so copy an author-edited document to
a safe location before rebuilding. Set `DOCX_PYTHON` to an interpreter with
`lxml` installed. The preparation machine used the bundled Codex Python.

To make a new comparison, explicitly supply a clean baseline:

```sh
DOCX_PYTHON=python3 bash scripts/render-submission.sh /path/to/baseline.docx
```

The optional comparison uses word-level changes attributed to JZ/Codex and
validates accepted/rejected content. It ignores formatting-only differences.
Without a supplied baseline, the script creates no redline or projections.
Inspect layout after rebuilding. The PDF reading copy in the current package
was exported from its Word file with LibreOffice; it is not a separate source.

## Source organization

- `index.qmd`, `_includes/` and `references.bib`: shared manuscript text,
  format-specific analysis sections, declarations and citations. The measurement
  narrative and `_includes/analysis-overview.qmd` are shared by Word and HTML;
  the overview contains the preprocessing table and compact LightLogR example.
- `_figures*.qmd`, `data/figures/` and `images/generated/`: R figure producers,
  data and exports.
- `assets/diagrams/` and `scripts/render-drawio.py`: editable diagrams and exports.
- `assets/figure-sources/` and `scripts/extract-metrics-panel.py`: published
  source artwork and the reproducible crop.
- `supplements/`: checklist source and Word template.
- `styles/` and `scripts/authors-block/`: citation style, manuscript template
  and title-page filters.
- `renv.lock`, `renv/` and `.Rprofile`: recorded R environment and bootstrap.

The source archive in `manuscript/reproducibility/` preserves this structure
without Git history, prior manuscripts, website caches or review directories.
Extract it into a new directory before reproducing outputs. The source manifest
records every included file and its SHA-256 checksum. Package installation and
licensed Arial fonts remain external prerequisites.

The online guide can be rebuilt with `quarto render --to html`. It uses the
reviewed manuscript narrative and all nine manuscript figures. The HTML format
retains expanded LightLogR tutorials, tabs, downloadable resources and practical
checklists in collapsible callouts. Its checklist page links the reviewed
12 November 2026 submission adaptation in PDF and Word; the original v1.2 PDF
remains available at its previous URL. All 27 R examples were retained unchanged
when the online guide was aligned with the reviewed text on 7 December 2026.

Quarto may
copy supporting website resources into output directories; these are generated
build products rather than authoring sources. The legacy `_manuscript/`
directory is unrelated to the current submission and remains untouched. Legacy
outputs and caches are excluded from source release archives by `.gitattributes`.

## Submission notes

The saved journal assessment and unsent editor enquiry are in
`manuscript/submission-notes/`. They retain the questions about article type,
word limit and APC. The coauthor-review record documents implemented comments,
reference checks and the completed competing-interest statements. The manuscript
retains the request to confirm CRediT roles and the archival DOI action. Local
preparation does not itself publish, submit, push or merge the project.
