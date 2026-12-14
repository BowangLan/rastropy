# Reusing a catalog for nearest sky matches

**A full ZTF partition took 1.26 seconds with Rastropy and 4.08 seconds
with Astropy in 103 consecutive batches.** The ratio of medians was 3.25×
with a paired 95% bootstrap interval of 2.63–3.52×. A single Astropy call
with all the queries available took 1.09 seconds. Batching constraints
matter when choosing an implementation.

[Usage](../../sky-search.md#nearest-neighbor-matching) ·
[All times, confidence intervals and memory](METRICS.md) ·
[Interactive comparison](timings.html) · [Parity obligations](PROOF.md) ·
[Machine-readable audit](AUDIT.json)

## What changed

In the [exploratory profile](raw/profile.log) a cached lookup of 32
positions against 2,097,152 rows took 184–260 ms. The first lookup spent
most of its time constructing a SciPy tree. The repeated lookup still
constructed Cartesian coordinates for all rows to discover their unit.

The [new path](../../../src/rastropy/coordinates/matching.py) knows
that a unit-sphere position is dimensionless. It leaves the initial
call to Astropy and uses the same SciPy tree, ERFA conversion of the
queries and Astropy angle calculation on later calls. [Rust](../../../rust/src/sky_search.rs)
checks the entire mutable catalog for nonfinite values, since even an
unselected position can cause a warning. With verified immutable bytes,
the tree can reuse that check. Most of the saving is from avoiding
repeated conversion. The native kernel does not select neighbors.

## Findings and limits

* **Real follow-up batches.** For 62 batches of 32 g-band queries against
  prepared r-band data from ZTF, median elapsed time fell from 1.841 s to
  53 ms, a 34.74× gain. One combined Astropy query took 31 ms.
* **Complete ZTF partition.** Starting with the 247,489,315-byte Parquet
  file, all 405,661 g-band positions were matched to the nearest of
  493,598 r-band entries in this partition. Of these, 215,920 were
  within one arcsecond. No candidate was closer by more than the
  independent numerical tolerance. There were 175 ambiguous cases.
  Astropy and Rastropy selected identical rows, including all these ties.
  Searching one tile excludes matches outside the tile. Proximity alone
  does not establish that two detections are of the same source.
* **SDSS DR7.** All 256 sampled name-derived positions selected the
  expected row in the full catalog of 105,783 quasars. Prepared matching
  was 4.25× faster. The file-to-match comparison was inconclusive, with
  an unfavorable 0.87× point estimate.
* **Scale.** The largest mutable catalog yielded 40.73× for four
  successive batches. Including immutable snapshot creation, catalog
  construction, first lookup and three later lookups on this size gave
  1.69×. The prepared immutable estimate of 97.21× failed the stability
  test. Its lower interval endpoint was 82.28×.
* **Coverage.** No comparison cleared 100×. Seven of 13 primary comparisons
  passed the improvement screen and six were inconclusive. The
  [selected API inventory](../../api-inventory.md) contains 30 guarded,
  17 partial and 56 reference entries. A guard can cover only a fraction
  of real calls. The [public workflow sample](../../workflow-mix.md)
  gives each of ten independent projects an equal vote. That is an
  engineering choice, with no claim to estimate the population of
  astronomers. These additional benchmarks give no project votes. The
  qualified count remains **0/10**, with nine required for the stated goal.

## Why these workloads

The [official matching guide](https://docs.astropy.org/en/stable/coordinates/matchsep.html)
and [function reference](https://docs.astropy.org/en/stable/api/astropy.coordinates.match_coordinates_sky.html)
describe matching, rank selection and retaining a search tree for repeated
use. The [Grizli GTable implementation](https://grizli.readthedocs.io/en/stable/_modules/grizli/utils.html#GTable.match_to_catalog_sky)
constructs ICRS coordinates and calls SkyCoord.match_to_catalog_sky. It
illustrates why fresh construction and a single-call control belong in
the experiment. These experiments do not measure Grizli runtime.

[Schneider et al. 2010](https://arxiv.org/abs/1004.1167) describe the
[SDSS DR7 catalog](https://classic.sdss.org/dr7/products/value_added/qsocat_dr7.php).
The [ZTF DR24 release notes](https://irsa.ipac.caltech.edu/data/ZTF/docs/releases/dr24/ztf_release_notes_dr24.pdf#page=17)
identify the two filters and the field, readout channel and coordinate
columns. The [partition](https://ipac-irsa-ztf.s3.us-east-1.amazonaws.com/ztf/enhanced/dr24/lc/hats/ztf_dr24_lc-hats/dataset/Norder=3/Dir=0/Npix=558/part0.snappy.parquet)
is public ZTF DR24 light-curve data made available through IRSA.
The batch boundaries, the one-arcsecond cut and the simulated catalogs are
our experimental choices. They do not imply a published scientific recipe.

## Measurement design

[The standard driver](campaign.py) runs the [shared workload definitions](../../../benchmarks/sky_match.py)
on CPU 0. Each call matches four consecutive batches of 64 positions.
Prepared cases share an actual Astropy-built tree across roles. The
candidate validates immutable inputs in the parity gate before timing.
Mutable inputs are scanned every call. Prepared timings include query
construction, slicing, matching, concatenation and thresholding. Fresh
runs rebuild the catalog and tree in every measured workload, including
the first native scan. Fresh SDSS also reads gzip, samples rows and decodes
identifiers. Simulations start from numeric arrays with 192 injected noisy
counterparts and 64 independent queries. Medium, large and super have
131,072, 1,048,576 and 2,097,152 catalog positions.

[The ZTF experiment](ztf.py) uses CPU 1. Prepared calls match the first
32 g positions in file order for each of 62 populated readout channels.
The query objects and tree are prepared before timing. Full calls read
five Parquet columns, convert coordinates to float64 and group g rows by
field and channel while preserving file order within each group. The
original r order defines returned indices. Timings include all coordinate
objects, an immutable catalog, tree construction, output concatenation
and the cut. Only positions and grouping metadata were needed. Network
transfer, original file hash verification and decoding individual light
curves are outside these clocks.

The baseline and its A/A control repeat the same Astropy operations.
The additional algorithm control combines all the same positions into
one Astropy call. It requires all queries in advance. Each run has a
parity gate, one warmup and 7–15 seeded randomized paired rounds. The
standard driver saves output arrays and compares warnings at the gate.
ZTF also hashes each timed output outside the clock. Results use ratios
of medians with 2,000 paired bootstrap resamples. An absolute deviation
above 5% for the A/A ratio disqualifies a speed claim. Improvement also
requires an interval above one and a gain exceeding the larger of 5% or
twice that deviation. A 100× finding requires a passing screen and lower
endpoint at least 100. Same-host work on other cores can contend for
memory or processor time. This includes package tests on CPU 2, some
overlapping build and validation work, and overlapping campaigns.
No CPU isolation beyond affinity is claimed. Inconclusive runs remain
in the record.

### ZTF group order

The first partition driver multiplied 16-bit field IDs by 64. High
fields wrapped and changed the order of groups. The [original driver](raw/ztf-first.py.txt)
and [results](raw/ztf_partition.jsonl) remain available. An independent
check based on field and channel masks caught the ordering issue. The
verifier enumerated 103 distinct pairs with 103 distinct original keys
and checked the permutation of every output by source row. All bytes
matched. The corrected driver widens to int64 before multiplication.
Both timing records are shown. The first is an audit record only and
its A/A check failed. The correction did not alter the library or the
eleven standard-driver measurements.

## Verification and reuse

The wheel passed **11,197 tests and 389 subtests** with 11 warnings. The
Rust suite passed 145 tests. The source distribution rebuilt to the same
52 package payloads. This is a development artifact for Linux x86-64 and
CPython 3.12. The [earlier ambient-state failure](../development220/REPORT.md#integrated-failure)
was absent in this run. Its cause remains open. An initial 3-row test
fixture expected six rows. A partial integration run also exposed a stale
forwarded-function identity expectation. Both were corrected and the
full suite was run from the start. The partial logs are retained.

From the project root use the locked environment with the benchmark-data
extra, a Rust compiler and the pinned ZTF file. The local inputs were
already available. The verifier checks the file SHA-256 before decoding.
The wheel and source package are retained alongside this report.

```sh
d=docs/benchmarks/development221
uv sync --locked --extra benchmark-data
uv run --locked --no-sync python -B "$d/verify.py" --require-green
uv run --locked --no-sync python -B -m pytest -q "$d/test_verify.py"
(cd "$d" && sha256sum --check --quiet SHA256SUMS)
```

The [raw input](../../../benchmark-results/inputs/ztf-dr24-npix558.parquet)
must be at `benchmark-results/inputs/ztf-dr24-npix558.parquet`. Its
SHA-256 is `d062798eacd410cc29b60b172b1f714f78f19d4aa6ccf249f6a52329a577eb30`.
The [SDSS file](../development210/inputs/sdss-dr7qso.dat.gz) is retained
in the repository. The [benchmark guide](../../benchmarks.md#repeated-nearest-neighbor-matching)
has shorter commands for new runs. Use empty output directories for new
experiments to preserve the original measurements. The [full-suite launcher](full.sh)
also records the separate Lightkurve environment and Kepler fixture used
on this host. Those external paths may differ on another machine.
