# Upstream scope check, 8 December 2026

The current package declares `astropy>=7.2,<8`. The coordinate experiments in
the latest evidence bundles use Astropy 7.2.4, NumPy 2.5.5 and ERFA 2.0.1.5.
This accepted dependency range is not evidence of complete parity for every
combination within the range. The current upstream stable documentation lists
Astropy 8.0.3, released on 17 November 2026. Supporting that release requires a
separate compatibility effort; these 7.2.4 results cannot be reassigned to it.
See the [official changelog](https://docs.astropy.org/en/stable/changelog.html#version-8-0-3-2026-11-17).

The upstream [I/O benchmark objective](https://github.com/astropy/astropy-roadmap/issues/30),
opened on 6 November 2026, calls for time and peak-memory measurements of whole
files and subsets at small and at least 1 GB sizes. It names tabular and raster
formats, including tile-compressed FITS images. The related
[comparison objective](https://github.com/astropy/astropy-roadmap/issues/31)
calls for relevant competing libraries and tracking of cases with substantial
time or memory overhead. These are useful corroboration that I/O and format
interoperability belong in the workflow mix. They are planned upstream work,
not measured Astropy performance results or a workflow-frequency distribution.
Our current fused coordinate volume experiment excludes image-body and survey
I/O, so it supplies no evidence for these objectives.

A targeted search for results of the first Astropy user survey located
[the official ESO announcement](https://www.eso.org/sci/publications/announcements/sciann17698.html)
and the already considered community-engagement report, but did not locate a
public frequency table suitable for population weights. This is a search
finding, not proof that no such data exists. The existing ten-project mix
remains an engineering selection. Neither it nor the new roadmap sources
establish that 90% of astronomers use the selected workflows. The original
100×/90% target remains unchanged and unmet.

Searches used `site.astropy.org "survey" "results" 2025`,
`Astropy user survey 2025 2026 results workflows`,
`site.github.com/astropy "user survey" "results"` and
`site.astropy.org "2025" "survey" "results"`. The roadmap issue metadata was
read directly through the GitHub connector; the stable changelog and survey
announcement were checked through web retrieval. No scientific fixture,
timing selection, resource policy or existing evidence bundle changed.
