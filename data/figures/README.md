# Figure data and provenance

The project uses R and knitr for every scientific transformation. Render the three
hidden producer documents from the repository root:

```sh
quarto render _figures.qmd
quarto render _figures-exposure.qmd
quarto render _figures-exploratory.qmd
```

The producers use the installed LightLogR package and export 600 dpi PNG and
vector PDF plots to `images/generated/`. The separate editable conceptual
diagrams also have SVG exports. The producers render as GFM notebooks, outside the website, so their R
code and results remain readable. The manuscript embeds the exported images.

## Spectral and geometric references

`_figures.qmd` reads `LightLogR::alphaopic.action.spectra` directly. The installed
version used was 0.10.3. Its α-opic functions derive from CIE S 026/E:2018 and its
photopic function from the CIE 2° standard observer. No extrapolation or
substitution for missing endpoint values is performed. The cosine response is
calculated explicitly as `cos(angle * pi / 180)`; it is an ideal geometric
reference, not observed device performance. Derived CSVs and the R session record
are in `derived/`.

Sources: [LightLogR](https://tscnlab.github.io/LightLogR/reference/alphaopic.action.spectra.html),
[CIE S 026/E:2018](https://doi.org/10.25039/S026.2018),
[CIE photopic data](https://cie.co.at/datatable/cie-spectral-luminous-efficiency-photopic-vision).
The upstream data retain their source terms; this record does not relicense CIE
material.

## Public light-exposure example

`exposure-input/` contains three unchanged public example files distributed with
LightLogR 0.10.3 and originating from the
[Guidolin dataset](https://doi.org/10.5281/zenodo.16895188). These are the same
files used by the approved English production source in
`SpitschanEtAl_BMCMed_2026/production/figure1/Figure_1.qmd`.

The producer is an adaptation of that source, with repository paths,
export names and self-contained citation wording changed. Its legend now reads
"Meets threshold" and "Outside threshold", and its caption and alt text clarify
logger placement and retained non-wear. These display changes distinguish the
sensor comparison from adherence to eye-level exposure recommendations. The
source data columns keep their original labels for exact comparison. The right export
margin is enlarged to keep the 24:00 tick label clear of the image edge in Word.
No data or analytical steps were changed. The source project
declares CC BY 4.0 in `CITATION.cff` and is archived at
[Zenodo](https://doi.org/10.5281/zenodo.20450929). Its public repository is
[SpitschanEtAl_BMCMed_2026](https://github.com/tscnlab/SpitschanEtAl_BMCMed_2026).

The retained method uses participant 205, 1 September 2023, the Europe/Berlin
time zone, paired rooftop measurements, five-minute aggregation, diary-derived
recommendation periods, and calculated civil dawn/dusk. It is an illustrative
individual day, not an estimate for a population. The pre-bed period is the
three hours before sleep; thresholds are those of
[Brown et al. (2022)](https://doi.org/10.1371/journal.pbio.3001571).

`exposure-reference/` holds the four unchanged derived CSVs from the approved
BMC production materials. The new producer checks exact R equality of the
recreated data with this reference. `derived/exposure/` contains the recreated
data, check result and session information, including input MD5 checksums.

## Editable conceptual diagrams

The workflow, auxiliary-data matrix and Global Light Commons overview have
editable draw.io sources in `assets/diagrams/`. They use native diagram
elements and a documented local renderer for repeatable SVG, PDF and PNG
exports. Regenerate them with:

```sh
python3 scripts/render-drawio.py assets/diagrams/*.drawio
```

The auxiliary-data matrix adapts Figure 2 in
[Zauner et al. (2026)](https://doi.org/10.1038/s44323-025-00067-9), CC BY 4.0,
with revised wording and layout. The GLC overview is based on the
[current framework documentation](https://globallightcommons.github.io/glc-framework/docs/)
and uses the official GLC logo. It replaces the earlier metadata-paper redraw;
that paper remains cited in the manuscript's discussion of metadata principles.
The overview covers package assembly, validation and a request for registry
listing subject to maintainer review. It is not an exhaustive schema diagram.
See `assets/diagrams/README.md` and its manifest for sources, export details and
verification limits.

## Executable manuscript example

`_includes/analysis-manuscript.qmd` uses the unchanged
`LightLogR::sample.data.environment` example to display gap-check output and
a daily time-series plot. It performs no exclusions, aggregation, interpolation
or insertion of artificial gaps. The figure is produced by knitr during the
Word render; its scientific computations and display transformation use R.

## Exploratory visualisations

`_figures-exploratory.qmd` uses all 51,840 observations in the six-day
`Participant` series from `LightLogR::sample.data.environment` (0.10.3).
It adds no exclusions or imputation. The five panels show the continuous
time series, fifteen-minute arithmetic means as a heatmap, a symlog histogram,
daily hourly means with their median across days, and a doubleplot. All
intervals use Europe/Berlin time. LightLogR's symlog transformation has base
10, threshold 1 lx and scale 1; zero is retained in every panel.

The histogram uses equal widths of 0.25 in symlog units. The inverse
transformation supplies the true lux boundaries for `geom_rect`, preserving
equal visual widths on the symlog axis. Heights are percentages
per bin using all 51,840 observations, not densities per lux. The first
interval, [0, 0.25) lx, includes all 18,467 zeros and the positive readings
below 0.25 lx. Bins are left-closed and right-open, except that the final bin
includes its upper endpoint. The full observed range is covered.

The doubleplot shows two adjacent days in each row with a shared symlog
vertical scale and zero baseline. Each row contains all ten-second values
from its date followed by the next date. The first day's observations appear
once; later observations deliberately appear twice on adjacent rows. All
51,840 original observations are represented in 95,040 plotted records,
without changing their values or timestamps. The unrecorded second half of
the final row is labelled and shaded, not filled with zero. No averaging is
used in the doubleplot.

Regenerate the notebook and all exports from the repository root with:

```sh
RENV_CONFIG_AUTOLOADER_ENABLED=false quarto render _figures-exploratory.qmd --to gfm
```

The tracked notebook also documents an export-only `knitr::purl()` and
`source()` command that avoids website rendering. Round 3's recorded render
used an identical source copy in an isolated local Quarto project so website
resources were not copied into the audit notebook.

The producer verifies unchanged inputs, sampling intervals, histogram bin
coverage and denominators, zero retention, and doubleplot duplication in R.
It exports 7.1-by-7.1-inch PNG (600 dpi), PDF and SVG files. Round 3 analytical
outputs, the rendered notebook, exact command and session record are in the
gitignored `manuscript/review-round-3/analysis/` directory; the round 2 audit
is preserved. R 4.6.1, LightLogR 0.10.3, ggplot2 4.0.3, dplyr 1.2.1,
lubridate 1.9.4 and patchwork 1.3.2 were used. Arial fonts are embedded in the PDF.
The final PNG and a page preview scaled to the manuscript's 6.2-inch width
were inspected for clipping and legibility. Doubleplot date and reference
labels use 9.5 pt and 9 pt in the 7.1-inch source, with no overlapping labels.

## Published metrics panel

`assets/figure-sources/Spitschan-Zauner-2026-Figure-2.pdf` is the author-supplied
vector Figure 2 from *Light Exposure as a Modifiable Determinant of Mental
Health*, [Spitschan and Zauner (2026)](https://doi.org/10.1007/s11920-026-01671-7),
*Current Psychiatry Reports* 28, 24. The article and figure are CC BY 4.0.
Panel A is reproduced, with panels B and C cropped away and no content changes.
The PDF crop and PNG rendering are reproducible with
`python scripts/extract-metrics-panel.py` (pypdf and Poppler required).
This optional PDF extraction utility is not part of the scientific R workflow.

## Form-factor illustration

The retained `images/wearing_locations.png` illustrates the designs credited to
Max Dobberkau in [Zauner, Biller and Spitschan (2025)](https://doi.org/10.12688/openreseurope.20985.1).
The companion ORE repository includes the individual illustration assets and
the published article acknowledges Max Dobberkau explicitly. Credit the
illustrator in the figure caption as well as citing the article. The article
is available under the Creative Commons Attribution licence; its underlying
data use CC BY 4.0 and code uses MIT.

CC BY 4.0: <https://creativecommons.org/licenses/by/4.0/>.

## Verification, 12 November 2026

- R 4.6.1; LightLogR 0.10.3; ggplot2 4.0.3; dplyr 1.2.1; tidyr 1.3.2;
  patchwork 1.3.2; ragg 1.5.0; svglite 2.2.2; Quarto 1.9.37.
- Both producer documents executed successfully with the installed library via
  `RENV_CONFIG_AUTOLOADER_ENABLED=false quarto render <producer>.qmd`.
  This explicitly bypassed the legacy project renv bootstrap, which waited for
  an unwritable sandbox lock; it did not restore or change the lockfile.
- All four exposure-derived tables matched their approved source tables exactly
  when read and compared in R with `all.equal(..., check.attributes = TRUE)`.
- PDF previews of every generated figure were inspected for clipping, overlap
  and legibility. The metric panel was checked against the complete source PDF.
- The system emitted a Fontconfig cache warning but embedded Arial text in the
  vector PDFs and produced readable PNGs. No scientific warning was suppressed.

### Placement and threshold interpretation

The published source study describes a spectacle-mounted ActLumus logger during
wake and instructed upward-facing bedside placement during sleep
([Guidolin et al., 2026](https://doi.org/10.3758/s13428-025-02823-y), Methods,
verified in the internal browser on 12 November 2026). The illustrative producer
uses the sleep diary, not the wear log, and retains non-wear measurements. Its
colours compare sensor readings with Brown thresholds; they do not establish
individual adherence to an eye-level exposure recommendation. The source
measurement tables and approved BMC computations are unchanged.

### Declared environment

The project `renv.lock` was updated from the installed R 4.6.1 library after the
independent review, adding patchwork, ragg, svglite and their font dependencies
and aligning the dependencies used by the successful renders. Use
`renv::restore()` with R 4.6.1 for a separate library. Package restoration from
remote repositories was not repeated in this session; execution was verified
against the recorded installed versions.
