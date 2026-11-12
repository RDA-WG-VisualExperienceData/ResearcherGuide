# Editable guide diagrams

The `.drawio` files are uncompressed, native diagrams.net/mxGraph documents.
Each label, box, icon component and connector is editable. They are the source
of the three conceptual figures. Scientific plots remain produced in R.

## Reproduce the supplied exports

From the repository root, with Python, ReportLab, Arial and Poppler installed:

```sh
python3 scripts/render-drawio.py assets/diagrams/*.drawio
```

The exporter reads the geometry, labels and styles from the draw.io XML and
writes SVG, vector PDF and 600-dpi PNG files under `images/generated/`, at
7.1 inches wide. It computes no scientific results. `--font-dir` can point to
a directory containing licensed copies of `Arial.ttf` and `Arial Bold.ttf`.

The local exporter deliberately supports only the primitives used here:
rectangles, rounded rectangles, ellipses, plain multiline labels, explicit
polylines/arrows and embedded PNG images. It stops for unsupported shapes,
HTML labels, grouped cells or automatically routed connectors. After adding
other diagram features, use native diagrams.net export or extend and verify
the renderer rather than assuming it implements every mxGraph feature.

These exports were produced by this local renderer. A native diagrams.net
application was not available in the preparation environment. The XML is not
a raster image or a pre-rendered SVG embedded in a nominal draw.io file.

## Editing in diagrams.net

Open a `.drawio` file with diagrams.net or the draw.io desktop application.
The page size and fixed line breaks preserve the manuscript layout. After
editing, save the uncompressed XML, regenerate the exports and inspect the
result at its actual manuscript width. A desktop installation can alternatively
export the edited source through its CLI, for example:

```sh
drawio --export --format svg --output workflow-overview.svg assets/diagrams/workflow-overview.drawio
drawio --export --format pdf --output workflow-overview.pdf assets/diagrams/workflow-overview.drawio
```

Native and local exports can differ slightly in font metrics and corner
rounding; do not mix versions without a layout check.

## Content and provenance

- `workflow-overview.drawio`: original Researcher Guide overview, revised to
  nine steps following Johannes Zauner's first author-review comments. The
  capture phase separates screening/briefing, supervision during collection,
  and storage/documentation. Quality control, provenance, privacy and metadata
  continue throughout.
- `auxiliary-data.drawio`: adapted from Zauner et al. (2026), Figure 2,
  *Auxiliary data, quality assurance and quality control for wearable light
  loggers and optical radiation dosimeters*,
  <https://doi.org/10.1038/s44323-025-00067-9>, CC BY 4.0. The author-requested
  cross-table presents wearable-device versus other sources in columns and
  time-varying records versus contextual information in rows. Examples are
  simplified and the arrangement is changed; the source must remain credited.
- `metadata-domains.drawio`: original explanatory diagram of the current
  Global Light Commons workflow, based on the official
  [framework documentation](https://globallightcommons.github.io/glc-framework/docs/),
  checked by the coordinating agent in the internal browser on 12 November
  2026. It describes metadata, package assembly and validation, followed by a
  request for registry listing and maintainer review. The registry records
  source versions and validation status and links to the source package; the
  diagram does not present it as an archive hosting the research data. It is
  a selective overview, not an exhaustive schema diagram. No schema-version
  number is embedded in the image.
- `GLC_Logo.png`: official Global Light Commons logo obtained by the
  coordinating agent through the internal browser from
  <https://docs.globallightcommons.org/assets/GLC_Logo.png>. Its bytes are
  embedded unchanged in `metadata-domains.drawio`; only its display size is
  adjusted, preserving its aspect ratio. The logo remains the project's
  artwork; it is not an original illustration by this guide's authors.

The PNG, SVG and PDF files use the existing manuscript figure basenames.
The older R blocks for these conceptual diagrams must not overwrite them.

`manifest.json` records the source and output hashes, export method and final
structural checks. Each canonical PNG was visually inspected. Exported PDF
text contains every source label; source labels fit both horizontally and
vertically, and a repeated export produces identical bytes for all nine
SVG/PDF/PNG files. Native diagrams.net opening/export verification is a
separate check and is not claimed by these local checks.
