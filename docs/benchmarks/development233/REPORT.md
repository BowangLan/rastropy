# Exporting target lists from SDSS and ZTF

The new Rust formatter took **0.574 seconds** to read, format and
write 899,259 ZTF positions. Original Astropy took **198.32 seconds**.
The 345× ratio describes four paired observations on this host.
Adding a field selection and visit-quality check reduced the median
speed ratio to **6.07×**. None of the filtered comparisons passed
the combined 100× and control stability requirements.

These results add zero complete project votes. The
[ten-project comparison](../../workflow-mix.md) remains at **0 of 10**
qualifying projects against a target of nine. The
[103-entry inventory](../../api-inventory.md) still has 34 guarded,
19 partial and 50 reference entries. The two new methods are outside
that fixed list. The project sample cannot estimate the proportion
of astronomers covered.

[Usage](../../coordinate-formatting.md) · [Detailed measurements](METRICS.md)
· [Interactive comparison](timings.html) · [Parity and limitations](PROOF.md)
· [Replay instructions](REPRODUCE.md) · [Audit](AUDIT.json)

## What was measured

| Survey | Input rows | Astropy, all | Scoped, all | All speed | Selected rows | Astropy, selected | Scoped, selected | Selected speed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ZTF DR24 first group | 131,072 | 28.077 s | 0.081 s | 344.78× | 2,101 | 0.602 s | 0.038 s | 16.04× * |
| SDSS DR12Q superset | 546,856 | 119.501 s | 0.392 s | 304.92× | 28,621 | 6.148 s | 0.114 s | 54.16× |
| ZTF DR24 full shard | 899,259 | 198.320 s | 0.574 s | 345.46× | 38,153 | 9.995 s | 1.646 s | 6.07× |

\* The first selected case was inconclusive even under the exploratory
rule. Two identical Astropy medians differed by 20.6% relative to the
control. The other two selected cases showed exploratory gains, but all
three identical-code intervals extended beyond the ±5% stability band.
The all-row comparisons lack identical-code controls, so even their
large lower interval bounds cannot qualify. Ratios use unrounded times.

The [driver](../../../benchmarks/coordinate_export.py) opens the file,
reads columns, constructs ordinary Astropy coordinates, applies the
specified selection, calls `to_string("hmsdms", precision=2, sep=":")`
and writes an ASCII list with one newline per row. Entering and leaving
the acceleration context and closing both files are timed. Original
Astropy calls remain in place for file I/O, coordinate construction
and selection in the timed comparison. No precomputed strings are used.
A competing Astropy baseline formats the two coordinate arrays
separately, then combines them with Python. The ratios against that
baseline were 131×, 77× and 109× in increasing input size. The
intervals for SDSS and the full ZTF shard both cross 100×. See the
[per-baseline medians and intervals](METRICS.md#all-rows).

* **SDSS.** The [DR12Q project](https://www.sdss4.org/dr15/algorithms/boss-dr12-quasar-catalog/)
  and [Pâris et al.](https://arxiv.org/abs/1608.06483) describe the
  survey and its visually inspected sample. We used the full superset
  FITS table and its big-endian double-precision RA and DEC columns.
  The selected case uses `CLASS_PERSON == 3` and `Z_VI > 3`.
* **ZTF.** The [DR24 documentation](https://irsa.ipac.caltech.edu/data/ZTF/docs/releases/dr24/ztf_release_notes_dr24.pdf#page=17)
  describes object and light-curve fields. We used float32 positions
  in Norder 3, Npix 558, part 0. The first row group is a subset of
  the full seven-group shard. The selected cases take positions less
  than one degree from (17°, −28°) with at least ten measurements.
  The first group uses `nepochs`. The full shard counts zero
  `catflags` across 18,700,759 visit flags. The selection cuts are
  workload choices, with no recommendation for a science sample.

The [design](design.md) and [locked inputs](raw/plan.sha256) specify
balanced six-round selected comparisons and four alternating pairs
per unfiltered baseline. Verification, downloads and process startup
are outside timing. Tests use warm local files, buffered output without
fsync, one CPU per process, single-thread numeric settings and fixed
hash seed. Processes overlapped other measurements and validation on
other CPUs. Median ratios and paired 95% bootstrap intervals describe
these few rounds. They do not measure cold storage, network throughput
or variation across hosts. The two ZTF inputs overlap and all results
share the same renderer.

## Why optimize this operation

The [Astropy guide](https://docs.astropy.org/en/stable/coordinates/formatting.html)
illustrates coordinate names and the
[Data Carpentry lesson](https://datacarpentry.github.io/astronomy-python/instructor/02-coords.html)
joins decimal coordinates for an archive query. The
[profile](raw/explore.log) shows 8,192 Angle formatting calls when
rendering just 4,096 sky positions. The
[Python adapter](../../../src/rastropy/coordinates/_format.py)
converts each column through Astropy and the
[Rust renderer](../../../rust/src/angle_format.rs) builds the two
fields together. This removes most per-element Python work.
Selecting a small fraction of a file leaves proportionally more time
in reading, counting and sky separation.

A [scan](incidence.py) of the [ten pinned releases](../development229/releases.json)
found [121 syntactic calls](raw/incidence.json) to `.to_string` in
1,089 Python files. Many receivers are units. Examples of actual
coordinate use include Photutils' `utils/_wcs_helpers.py` line 278,
Gammapy's `catalog/hess.py` lines 171–172 and SunPy's
`coordinates/sun.py` lines 471–475. These include diagnostics and
scalar formatting. The scan cannot infer runtime types, call frequency
or the prevalence of survey-scale exports.

The [consumer checks](raw/consumers.json) matched the reference for
the guide's naming pattern, decimal lists, and Photutils' invalid
projection error. A four-position list and a scalar error stayed in
Astropy. A 128-position error is an explicit stress case. On the
first 8,192 SDSS rows only 1,993 rounded names matched the original
identifier even after using the survey's displayed precision.
Keep original identifiers for cross-matching.

## Validation status

Both the original-class scope and automatic local class passed all six
[preflight comparisons](raw/gate2.jsonl). Complete unfiltered files
were compared byte for byte. Selected files were checked using
independent projections and SHA-256. The [arithmetic checks](proof.py)
establish a rounding lemma and numeric bounds. The public API is
validated empirically. Default warning behavior is platform-sensitive.

The [full installed suite](raw/complete.log) recorded **15,076 passes
and one failure** in legacy time-series processor-state restoration.
The isolated file passed, but the strict full-suite failure stands.
See the [control experiment and remaining obligations](PROOF.md).
The archived wheel is a development build.
