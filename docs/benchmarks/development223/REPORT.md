# Combining sky coordinates and ranking survey targets

**One of 14 timed cases cleared a 100× lower confidence bound and the
stability screen.** Starting with 1,984 individual ZTF targets in memory,
assembling a SkyCoord, calculating angular separations and sorting them
took a median 9.75 ms with Rastropy and 1.199 s with Astropy. The ratio
was 122.98× with a paired 95% interval of 117.10–134.51×. A specialist
implementation that gathered numeric columns took 19.66 ms, giving a
much smaller 2.02× advantage for Rastropy.

**The end-to-end evidence is weaker.** Reading 899,259 ZTF positions,
combining groups and selecting a field measured 1.16×. Reading the
105,783-row SDSS catalog through field selection measured 1.65×. Both
estimates were inconclusive because duplicate Astropy controls disagreed
by more than 5%. Using numeric columns directly had the lowest median
in both file cases. The separate ZTF NumPy workflow stopped before
timing when two Astropy calls disagreed on warnings.

[All times and memory](METRICS.md) · [Interactive comparison](timings.html) ·
[Parity argument and gaps](PROOF.md) · [Audit](AUDIT.json) ·
[Using the library](../../coordinate-batches.md)

## Why these workflows

The [Astropy SkyCoord guide](https://docs.astropy.org/en/stable/coordinates/skycoord.html)
covers vectorized coordinates. The [concatenation guide](https://docs.astropy.org/en/latest/api/astropy.coordinates.concatenate.html)
recommends NumPy concatenation starting in Astropy 7.2. In the
[retained public sources](../development218/DIRECT.md), four of ten
projects contain 22 direct SkyCoord calls. The source survey counts
all forms of construction. The proportion using eligible batches is
unknown. [Astroplan's target collection code](https://github.com/astropy/astroplan/blob/main/astroplan/target.py#L365-L486)
also illustrates combining components explicitly. This motivates
including a vectorized control. The measurements here do not run
Astroplan's scheduler.

The [ten-project workflow mix](../../workflow-mix.md) uses public
recipes, papers and project sources. The engineering target requires
nine complete project successes. No case here earns a project vote.
The [ledger](../../workflow-replay/execution-status.json) remains at
0/10 qualified for 100×. The [inventory](../../api-inventory.md)
contains 32 guarded, 17 partial and 54 reference entries. Static call
counts and the inventory do not measure usage by astronomers. The
original 80–90% API and 90% workflow objectives remain unestablished.

## What was timed

The [standard cases](../../../benchmarks/sky_batch.py) use the original
Astropy class and the same NumPy functions. Each candidate call includes
entering and leaving the acceleration scope. Array shape, class, frame,
representation and units are checked on every invocation. The standard
harness compares the flattened coordinate columns and selection masks
before timing. The supplementary drivers hash the full result of every
invocation and check the restored class bindings outside the clock.

* **SDSS DR7.** The [survey catalog](https://classic.sdss.org/dr7/products/value_added/qsocat_dr7.php)
  and [Schneider et al.](https://doi.org/10.1088/0004-6256/139/6/2360)
  describe the quasar sample. We retained all 105,783 published rows, in
  order. Splitting when the one-minute right ascension bin changes gives
  1,191 consecutive groups. The block case starts with those SkyCoords.
  The file case includes gzip reading, parsing, finding boundaries and
  constructing the groups. Both use a strict 10° radius about ICRS
  (180°, 30°). Both select 3,985 targets. The [target driver](targets.py)
  starts with those separate scalar SkyCoords, assembles them, measures
  separation and returns a stable ranking. Input object creation and
  initial field selection are outside that ranking clock.
* **ZTF DR24.** The [release notes](https://irsa.ipac.caltech.edu/data/ZTF/docs/releases/dr24/ztf_release_notes_dr24.pdf#page=17)
  describe the filter, field and readout-channel identifiers. We read
  a single [public IRSA partition](https://ipac-irsa-ztf.s3.us-east-1.amazonaws.com/ztf/enhanced/dr24/lc/hats/ztf_dr24_lc-hats/dataset/Norder=3/Dir=0/Npix=558/part0.snappy.parquet)
  containing 405,661 g and 493,598 r light curves. All implementations
  promote the stored float32 positions to float64 before creating objects.
  The [small target set](ztf.py) uses the first 32 g rows per represented
  channel in file order, preserving the [earlier selection](../development221/REPORT.md).
  The 62 channels supply 1,984 individual SkyCoords. The measured call
  builds their coordinate array, measures separations from (17°, −27°)
  and returns the stable ordering. This deterministic subset is a proxy
  for received targets. It is neither a random sky sample nor a survey
  pipeline. Input construction and file access are excluded.
* **ZTF file.** The [file driver](ztf_list.py) includes Parquet decoding
  of five columns, stable ordering by filter, field and channel, forming
  182 groups, combining with SkyCoord(blocks), measuring separation and
  selecting the 120,134 positions strictly inside 1°. This counts
  light-curve positions and does not deduplicate physical sources.
  The earlier [NumPy attempt](raw/ztf-file.jsonl) failed at its reference
  check. Only the list-constructor case contributes a file timing.
* **Scaled inputs.** Simulated fields use independent random centers,
  Gaussian offsets with 0.08° standard deviation and wrapped longitudes.
  The three tiers use 400 × 250, 500 × 2,000 and 512 × 8,192 positions.
  Calls start from prebuilt blocks. Each tier tests list construction,
  axis-zero concatenation and stacking. The stack preserves its 2D shape
  until comparison. The optional 10-million-position tier was not timed.

The control extracts numeric degree components and calls SkyCoord once.
It uses NumPy fromiter on scalar targets, and NumPy concatenation or
stacking of raw component arrays on prepared blocks. In file workflows
it uses the parsed coordinates directly and avoids making intermediate
objects. This requires knowing the frame, components and units in advance.
It serves as a practical alternative when the pipeline owns the columns.

## Measurement design

The release wheel was installed in a separate directory. The benchmark
ran with Python 3.12.16, Astropy 7.2.4, NumPy 2.5.5, SciPy 1.18.1 and
PyArrow 23.0.0 for ZTF. Thread counts were fixed at one. The
[standard campaign](campaign.py) pinned list construction and SDSS to
CPU 0 and NumPy operations to CPU 1. The full suite ran on CPU 2.
Some jobs overlapped on the same host. CPU affinity cannot eliminate
memory contention, shared-cache effects or scheduling noise.

Each case has two unmodified Astropy arms, one scoped Rastropy arm
and one numeric control. Standard runs used one warmup and 7–15 paired
rounds with shuffled order. Their peak resident sets include setup and
result storage in separate processes. The supplementary drivers used
one warmup per arm, then one randomized block of all 24 permutations
for SDSS targets and ZTF file, and two such blocks for ZTF targets.
These three cases omit separate memory measurement. In total there
are 211 timed rounds and 844 timing samples. Gate and warmup runs are
excluded. In-memory objects may already have lazy descriptors populated.
File tests read local storage with a potentially warm operating-system
cache. No discarded timing cases or automatic retries were used.

The primary statistic divides the median time of the first Astropy arm
by the median candidate time. Each bootstrap draw resamples paired round
indices together across arms. We use 2,000 draws and the 2.5th and 97.5th
percentiles. The Astropy-to-Astropy point ratio must differ from one by
at most 5%. We also require at least five rounds, an effect exceeding both
5% and twice the observed control drift, and an interval strictly on
one side of one. A 100× finding requires the lower bound to reach 100.
These intervals describe repeated timings on this host. They do not
correct for selection of many operations or estimate user prevalence.

Four cases passed the faster screen. Besides ZTF target ranking, NumPy
concatenation reached 10.73× at 100,000 and 34.61× at one million, and
stacking reached 24.10× at 4,194,304. Ten timed estimates were inconclusive.
These include the SDSS ranking at 138.83×, with an Astropy-to-Astropy ratio
of 0.921, and the largest list constructor at 0.77× with 495.7 MiB peak
versus 433.4 MiB. The latter is a possible regression. The list path
still invokes Astropy's parser after assembling both temporary columns.

For ZTF targets the two Astropy medians differed by 1.25% and their
ratio interval was 0.97–1.12. In a post-hoc sensitivity check, swapping
their labels gave 121.47× [115.81, 126.98]. The two complete 24-round
blocks gave 129.89× [115.77, 141.14] and 122.40× [113.71, 133.44].
These are alternate summaries of the same data, with no extra votes.

## Independent verification

[verify.py](verify.py) recomputes role schedules, time summaries and
uncertainty from journals, checks file and build identities, and regenerates
all simulated positions. For SDSS it reads fixed-width fields and computes
a Cartesian dot product for membership. For ZTF it selects channel indices
and reconstructs all groups by Boolean masks. A haversine calculation
independently reproduces rankings and file selections. Maximum errors
in distance were below 1.6 × 10⁻¹⁴ degrees. Reference and candidate
output arrays agreed byte for byte in the recorded comparisons.
Identical array blobs share storage by hash. Adjacent manifests record
the producer's observations. See the [precise limits](PROOF.md).

The [source snapshot](sources.tar.gz) covers 123 files. The
[wheel](rastropy-0.13.0-cp312-cp312-manylinux_2_38_x86_64.whl) and
[source distribution](rastropy-0.13.0.tar.gz) are retained. An
[independent rebuild](rebuild.sh) reproduced all 54 package payloads,
including the extension. The [test snapshot](tests.tar.gz) includes the
new tests. The extension's changed digest was qualified against 960
existing MAD cases before adding the matching build entry. These builds
are local development artifacts.

## Reproduce

Use the repository root, Python 3.12 and a Rust toolchain. The
[SDSS file](../development210/inputs/sdss-dr7qso.dat.gz) is bundled. The
[ZTF partition](../../../benchmark-results/inputs/ztf-dr24-npix558.parquet)
is stored separately at `benchmark-results/inputs/ztf-dr24-npix558.parquet`.
Use the public URL above if the input is absent. Its SHA-256 must be
`d062798eacd410cc29b60b172b1f714f78f19d4aa6ccf249f6a52329a577eb30`.
The audit requires that partition and checks its digest before reading.

```sh
d=docs/benchmarks/development223
uv sync --locked --extra benchmark-data
uv run --locked --no-sync python -B "$d/verify.py"
uv run --locked --no-sync python -B -m pytest -q "$d/test_verify.py"
(cd "$d" && sha256sum --check --quiet SHA256SUMS)
```

The default audit verifies the retained outcomes, including failures.
Adding `--require-green` returns 1 because the full suite has a failed
time-series state assertion. The [full-suite launcher](full.sh) records
the host's additional Lightkurve environment and Kepler data paths.
The [upstream test driver](upstream.py) uses the original installed tests.
Use the [benchmark commands](../../benchmarks.md#coordinate-batches-and-survey-target-ranking)
to collect new results. The original drivers use exclusive output files
to protect the evidence. Use a fresh checkout or a separate output root
when running those drivers. Do not overwrite the retained runs.

### Run fresh measurements

The [replay driver](replay.py) installs the archived CPython 3.12 Linux
x86-64 wheel with uv, checks the current source identity and writes to a
new directory. It uses Linux taskset, CPU 0 for most measurements and
CPU 1 for the NumPy campaign. Run after the dependency sync above. To
repeat a case choose a new, unused output path.

```sh
d=docs/benchmarks/development223
uv run --locked --no-sync python -B "$d/replay.py" check benchmark-results/new-coordinate-check
uv run --locked --no-sync python -B "$d/replay.py" ztf-targets benchmark-results/new-ztf-targets
uv run --locked --no-sync python -B "$d/replay.py" standard-list benchmark-results/new-list
uv run --locked --no-sync python -B "$d/replay.py" standard-numpy benchmark-results/new-numpy
```

The other case names are `sdss-targets`, `ztf-file-list` and
`ztf-file-numpy`. The latter can exit at a warning mismatch before
measurement. The `check` replay reproduced the [randomized result](raw/differential.json)
byte for byte in a separate install. A new measurement is separate
evidence and does not change this report.
