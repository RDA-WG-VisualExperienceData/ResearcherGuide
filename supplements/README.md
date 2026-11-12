# Field-study checklist supplement

`field-study-checklist.qmd` adapts the original checklist v1.2 in
`output/pdf/light-dosimetry-field-trial-checklist.md`. The original Markdown
and PDF are preserved. This supplement updates the GLC schema and resource
links and removes numerical examples whose exact public source could not be
verified. It retains all 91 practical checklist actions, attribution, and
funding text. No research data are processed by this document.

The nested Quarto project renders only this source into `../manuscript`.
The root website's explicit render list excludes it.

From the repository root:

```sh
R_PROFILE_USER=/dev/null quarto render supplements/field-study-checklist.qmd --to typst
R_PROFILE_USER=/dev/null quarto render supplements/field-study-checklist.qmd --to docx
```

Outputs:

- `manuscript/supplementary-file-1-field-study-checklist.pdf`
- `manuscript/supplementary-file-1-field-study-checklist.docx`

The PDF uses two columns on A4, 9.5-point Arial body text, and four pages.
The Word file uses a separate reference document with 10.5-point body text,
editable native checklist items, and seven pages in continuous single-column flow. It is
intended for editorial editing, so its pagination differs from the PDF.

`field-study-checklist-reference.docx` is generated from Pandoc's bundled
default reference document by `make-reference.py`. The template is included
so rendering does not require Python. To regenerate the template, use a
Python environment with `python-docx` installed:

```sh
python3 supplements/make-reference.py
```

Validated with Quarto 1.9.37, Typst 0.14.2, Pandoc 3.8.3, and python-docx 1.2.0.
PDF pages and a LibreOffice rendering of the Word file were inspected visually.
The updated source uses English (United Kingdom) document language and keeps
source links active in both output formats.
