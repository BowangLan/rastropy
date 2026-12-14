# Fixed-width catalogs and a quasar pair search

**From the compressed SDSS file through the final selection, Rastropy took
0.737 s and Astropy took 37.915 s at the median.** The measured speedup was
**51.45×**, with a paired 95% interval of 41.95–59.11×. Reading and unpacking
alone took 0.629 s on Rastropy. The entire calculation would have to finish
within 0.379 s to reach 100× at the measured Astropy median. Improving the
search alone cannot close this gap with the current reader times.

[All measurements](METRICS.md) · [Interactive comparison](timings.html) ·
[Correctness and open obligations](PROOF.md) · [Audit](AUDIT.json) ·
[Raw records](raw/) · [Checksums](SHA256SUMS)

## What changed

Use `from rastropy.table import Table, QTable` and the existing
[`read` call](../../table.md#reading-fixed-width-catalogs). The Astropy
registry, header processing and output construction still run. For five
explicit text formats, a local splitter can skip discarded columns and use
Rust to trim retained fields. Three untyped fixed-width formats also support
direct integer and decimal conversion. The CDS and MRT formats retain their
original Astropy converters. There is no change to ordinary FITS or ECSV
reading. The library still depends on Astropy.

The [initial profile](raw/probe.log) counted 7,827,942 token-processing
calls when requesting three columns out of 74. The new route processes
317,349 retained fields on that call. The profiling and reversible dispatch
approach follows the example of [fast-anything](https://github.com/EL4CTEO/fast-anything).
Profile times are excluded from the results.

## Where the workload comes from

* The [Astropy unified text interface](https://docs.astropy.org/en/stable/io/unified_table_text.html)
  and [fixed-width gallery](https://docs.astropy.org/en/stable/io/ascii/fixed_width_gallery.html)
  describe these formats and column positions. The actual differential
  reference is the installed Astropy 7.2.4 release.
* The [SDSS DR7 release](https://classic.sdss.org/dr7/products/value_added/qsocat_dr7.php)
  and [Schneider et al.](https://arxiv.org/abs/1004.1167) describe the 105,783
  spectroscopically confirmed quasars used here. The [pinned input](../development210/inputs/sdss-dr7qso.dat.gz)
  includes its own field dictionary. The file has 80 physical header lines,
  of which 78 are nonblank, and 490 ASCII bytes per data row before the newline.
* [Prochaska et al.](https://arxiv.org/abs/1308.6222) motivate the use of a
  one-proper-Mpc aperture around a foreground quasar. The full-catalog
  self-search, Planck18 cosmology and redshift cut are benchmark choices.
  They do not reproduce the paper's sample or its absorption analysis.

These are supplemental catalog measurements. They cast **zero** votes in
the [public-project mix](../../workflow-mix.md). The target remains nine of
ten qualifying complete workflows. The [API inventory](../../api-inventory.md)
now has 27 guarded, 17 partial and 59 reference entries out of 103 selected
entries. Neither count measures how often astronomers use these operations.

## Try the workflow

[The offline example](../../../examples/sdss_pairs.py) reads just the three
required offsets, computes angular apertures and lists the first five pairs.
Use `uv run --locked --no-sync python examples/sdss_pairs.py` after installation.
Add `--astropy` for the upstream implementation. This short example uses
the narrow schema. The main pipeline benchmark below exercises projection
from the complete 74-field schema.

## What was timed

The [reader cases](../../../benchmarks/fixed_width.py) use exactly the same
schema and input for both libraries. Deriving the 74 positions from the
dictionary and checking the file digest happen before measurement. Each
timed call includes decompressing the complete local file, reading the
table, testing its class, size and names, and exposing its columns and masks
as arrays. The principal projected case uses `include_names` for RA, Dec
and redshift. It measured **6.79×** [6.03, 7.38] and 262 MiB peak RSS
against 539 MiB for Astropy. The [three-offset control](narrow.py) supplies
only these three positions to both readers, without a projection step. It
times just the public read, then checks each output against the stored
projection. In this control Astropy took 0.997 s and Rastropy 0.661 s,
**1.51×** [1.32, 1.53]. Most of the larger gain on the wide schema comes
from avoiding work on fields that the user discards. Supplying just the
needed offsets also helps users who stay with Astropy.

The full 74-field case produced a raw ratio of 7.30×, but its reference
repeat differed by more than 5%. The original result is **inconclusive**.
A separate eleven-round [confirmation](confirm.sh) was specified once after
this failure. It measured **10.14×** [9.23, 11.10] with medians of
10.239 s for Astropy, 10.431 s for the reference repeat and 1.009 s for
Rastropy. Both outcomes are retained separately. The variability rules out
treating the confirmation as a guaranteed gain.

The [complete calculation](composed.py) starts with the same compressed
file and three-of-74 projection. It constructs Planck18 angular limits, a
new sky catalog and its search structures, searches the catalog against
itself and selects pairs with background redshift greater than foreground
redshift plus 0.2. It switches the table, cosmology and coordinates imports
together. The warm-up trace confirms Rust dispatch on all three paths.
A nested clock starting after column extraction gives **275.27×**
[210.50, 317.44] from loaded arrays. Both clocks describe the same calls.
The [earlier NumPy loader experiment](../development216/REPORT.md) used
a different input operation and is kept separate.

All 18 calculation calls, including warm-ups, reproduced the [independent
Astropy output from the NumPy loader](../development216/raw/arrays/sky_sdss_pipeline/medium/primary/manifest.json)
for the two index arrays, angular and physical separation arrays and two
selected index arrays. This covers **112,222 ordered matches and 3,192
selected pairs**, including output order and units. The largest relative
angular-limit difference was 5.32 × 10⁻¹⁵. The 75,028 changed limits
illustrate why the cosmology comparison uses a tolerance. Every reader
field is checked exactly. [Independent slices](crosscheck.py) decoded all
7,827,942 survey cells and checked all 105,783 object-name mask bits.
Exactly 27,652 names were missing.

For scaling, the generated inputs contain six fixed-width fields for object
ID, coordinates, redshift, magnitude and flag. Both implementations receive
the same decoded text, either reading all fields or selecting the coordinates.
There are 100,000, 500,000 and 1,500,000 rows. The largest input represents
9 million fields. Input generation and hashing precede the clock. Unlike the
real catalog cases these measurements exclude file I/O.

All six-field cases passed the timing screen. The ratios were 5.69×,
5.36× and 4.82× with increasing size. For 1.5 million rows the elapsed
times were 11.73 s and 2.43 s. The respective process peaks were 1,060 and
516 MiB. All three two-field cases passed the output checks but missed the
A/A timing threshold. Their estimated ratios remain inconclusive.

## Timing and provenance

Each case uses one pinned logical CPU and one numerical-library thread.
Different jobs shared the host. Caches were warm and hardware was not
reserved. Each round shuffles Astropy, a second independent Astropy call
and Rastropy using seed 20261206. There is one warm-up round. The SDSS
projection and three-offset control have seven measured rounds. Full read
and pipeline have five, and the separate confirmation has eleven. The
generated cases use nine at medium size and five at larger sizes. The
reader harness performs a separate full-output check before warm-up and
collects peak RSS in two fresh processes. The clock uses nanoseconds. Each
paired resample draws round indices for all three roles together. The
interval covers the 2.5th to 97.5th percentiles of 2,000 bootstrap ratios
of medians. Small sample sizes and shared CPU resources limit precision.

A faster verdict requires the Astropy median ratio within 5% of unity, a
speed gain above both 5% and twice the reference discrepancy, and a lower
speedup endpoint above one. The A/A interval is printed as an additional
diagnostic. The reader stores raw values in NPY without pickle and records
the original producer's storage observations separately. All outcomes,
including inconclusive comparisons, are in [the tables](METRICS.md).

## Corrections during validation

The [initial recorder](initial/sources.tar.gz) rejected Unicode columns
before timing the full read. The next recorder stored lossless byte views
with the Unicode dtype in the key. It exposed [one storage discrepancy](raw/before/arrays/read_sdss_all/medium/primary/manifest.json).
The registry's conversion into a local Table subclass left a view of the
object-name mask. Astropy Table owned this mask. The corrected adapter copies
an ordinary one-dimensional mask in that situation and preserves QTable's
view. The correction also applies to forced delegation with the standard
registered reader. Both failed full-table attempts stopped before timing.
The partial test run on the [superseded build](before/) was stopped for the
correction. The corrected wheel has a fresh full-suite run, survey and
scaled measurements and complete pipeline. Earlier manifests share their
byte-identical NPY payloads with the corrected [arrays](raw/arrays/). The
auditor checks the differing ownership observation explicitly.

## Validation record

The measured wheel passed **10,600 Python tests and 389 subtests**. The
[full log](raw/full.log) includes eleven warnings. The [Rust run](raw/cargo.log)
passed 138 tests and Clippy. The [184 focused checks](raw/focused.log)
overlap the full suite. The [960 MAD regression checks](raw/qualify.log)
preceded adding this rebuilt binary to the existing numerical allowlist.

For each of [1,000 deterministic generated cases](raw/differential.json),
the tests compared an independent Astropy call with both automatic dispatch
and forced delegation. In automatic mode 355 cases used Rust, 275 returned
through Astropy and 370 matched an exception. The [13 negative checks](test_verify.py)
cover altered measurements, missing samples, changed output bytes, metadata
and the pre-correction mask discrepancy. [Rebuilding the sdist](raw/rebuild.json)
reproduced all 50 installed package files, including the extension.
The [example output](raw/example.log) also matched for both imports.

## Reproduction

The [wheel](rastropy-0.13.0-cp312-cp312-manylinux_2_38_x86_64.whl) targets
CPython 3.12 on x86-64 Linux. There is a [source distribution](rastropy-0.13.0.tar.gz),
a [measured source snapshot](sources.tar.gz) and a [test snapshot](tests.tar.gz).
Use the [uv installation steps](../../../README.md#install-with-uv) and the
[reader CLI](../../benchmarks.md#datasets-and-workloads) for new measurements.
The archive verifier needs NumPy, the linked SDSS input and the earlier
pair-output blobs. Run from the repository root with assertions enabled.

```sh
d=docs/benchmarks/development217
(cd "$d" && sha256sum -c SHA256SUMS)
uv run --locked --no-sync python -B "$d/verify.py"
PYTHONPATH="$d" uv run --locked --no-sync python -B -m pytest -q "$d/test_verify.py"
```

The exact [campaign](campaign.py), [pipeline](composed.sh), [narrow check](narrow.sh),
[confirmation](confirm.sh), [package rebuild](rebuild.sh), [focused tests](checks.sh)
and [full tests](full.sh) record this host's paths, CPU numbers and dependency
profile. The full suite additionally used cached Kepler data and a Lightkurve
profile. These archival scripts expect new result directories and the
measured wheel. Digest pins and host paths will differ on another build.
