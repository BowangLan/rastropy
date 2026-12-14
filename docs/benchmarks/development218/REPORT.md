# Reading a compressed quasar catalog and finding close pairs

**From a local gzip file to 3,192 ordered quasar pairs, the median was
0.397 s with Rastropy and 39.850 s with Astropy.** The ratio of medians
was 100.41×. The 95% interval of 86.19× to 112.80× falls short of the
required lower bound of 100×. With the three columns already loaded the
same runs measured 246.32× (217.27× to 296.92×). Reading and unpacking the
file took a median of 0.258 s on the accelerated path.

[All timings and memory results](METRICS.md) · [Audit data](AUDIT.json) ·
[Correctness arguments and limits](PROOF.md) · [Calls in ten public projects](DIRECT.md)

## What a caller changes

Switch the import to `from rastropy.table import Table` or use the local
`QTable`. Standard fixed-width calls keep their options. The
[offline example](sdss_pairs.py) also changes the coordinate, unit and
cosmology imports. It supplies just the three necessary field offsets.
The main timing experiment supplies all 74 offsets to both readers and
chooses three columns with `include_names`. The saved example and the
timed experiment use different reader arguments.

[Astropy's ASCII guide](https://docs.astropy.org/en/stable/io/ascii/read.html)
and [fixed-width examples](https://docs.astropy.org/en/stable/io/ascii/fixed_width_gallery.html)
describe these reading patterns. The implementation is gated to the locked
Astropy 7.2.4 and NumPy 2.5.5 environment. This is a development build of
Rastropy 0.13.0 with a dependency on Astropy. Use the wheel hash to distinguish
it from earlier development builds carrying the same version.

## Workload

The [SDSS DR7 quasar catalog](https://classic.sdss.org/dr7/products/value_added/qsocat_dr7.php)
contains 105,783 quasars described by [Schneider et al.](https://arxiv.org/abs/1004.1167).
Using the [retained gzip file](../development210/inputs/sdss-dr7qso.dat.gz)
and its data dictionary, the timing starts before opening the local file.
It includes decompression and reading right ascension, declination and
redshift, computing a proper 1 Mpc aperture at each foreground redshift with
Planck18, constructing SkyCoord, searching the catalog against itself and
selecting ordered pairs with background redshift greater than foreground
redshift plus 0.2. The aperture follows the scale used in
[quasar-pair research](https://arxiv.org/abs/1308.6222). The model and
redshift cut are benchmark choices. This exercise makes no attempt to
replicate a paper's scientific selection.

The [pipeline](composed.py) excludes downloads, imports, hash checks,
dictionary extraction, post-call comparisons and display. It uses fresh
tables and coordinates on each call. The operating system may cache file
pages. The separate [narrow read](narrow.py) gives both implementations only
three offsets with the default guess policy. The [eight reader cases](campaign.py)
include two real gzip reads and two operations on each of three generated
six-field catalogs with 100,000, 500,000 and 1,500,000 rows. The generated
fixtures start as decoded strings with generation outside the read timer.
Their results do not predict gzip throughput.

## What changed

[Profiling](raw/profile.log) the preceding build implicated decompression,
line splitting and repeated Python scans. The new Rust path indexes ASCII
rows once, retains comments and the real header for Astropy, and reads
selected fields from immutable storage. It uses the bundled C library
[libdeflate](https://github.com/ebiggers/libdeflate) for bounded single-member
gzip files through Rust FFI. A tentative one-pass numeric projection retries
full columns when necessary. The separate reference inputter, splitter and
converter fallbacks preserve access to Astropy for unsupported inputs.
The [previous experiment](../development217/REPORT.md) used different runs
and loads. No controlled claim about the speed difference between builds
follows from comparing their ratios.

## Validation

* The [independent field checker](crosscheck.py) uses Python gzip, the data
  dictionary and ordinary Python numeric conversion. It checks all 7,827,942
  cells, including the stored text under 27,652 masked names and all 105,783
  mask bits. Values, dtypes and recorded array layout match the reference
  captures on both real and generated reads.
* The 36 pipeline evaluations include a warmup per backend. Each checks all
  three input arrays, both ordered match lists, angular and physical
  separations and the two filtered index arrays against retained evidence.
  There were 112,222 matches before filtering and 3,192 selected pairs.
  Intermediate apertures are compared with relative tolerance 2 × 10⁻¹¹
  and zero absolute tolerance. Of 105,783 radii, 75,028 differed in their stored
  values. The maximum relative error was 5.32 × 10⁻¹⁵.
* A separate [declination sweep](angular.py) evaluated 45,457,544 ordered
  candidates using the haversine formula. It recovered the same membership.
  The nearest boundary was 0.01184 arcseconds away. Only this independent
  membership check sorts neighbors. The raw library results must match the
  original traversal order.
* The standalone [example check](consumer.py) reran both import choices and
  compared all three selected columns, their units, types and metadata.
  The [call survey](DIRECT.md) applies a separate set of 61 tests including
  48 exercises of targets that recur in the public code.
* The installed wheel passed 10,717 Python tests and 389 subtests with 11
  warnings. A subset of 301 reader and buffer tests ran separately. Rust
  passed 141 tests. The [1,000 generated trials](differential.py) and
  [960 gzip trials](compressed.py) yielded 3,920 comparisons with Astropy
  across automatic and forced-reference modes. The 24 verifier tests include
  deliberate corruption. Test sets can overlap and their counts should not
  be summed as independent evidence.
* The [960-test numerical check](raw/qualify.log) preceded extending the
  existing MAD binary allowlist for this exact build. [The source rebuild](raw/rebuild.json)
  compares every installed package payload, including the native extension
  and [third-party notices](../../../src/rastropy/THIRD_PARTY_NOTICES.txt).
  Matching payloads do not require the ZIP containers to have identical dates.

## How to read the measurements

One CPU per timing worker, thread counts of one, a warmup round, then
randomized round order with two Astropy calls and one Rastropy call.
The seed was 20261206. The pipeline used 11 measured rounds. The three-field
compressed cases used seven each. All 74 fields and both medium generated
cases used nine each. Larger cases used five each. Readers ran on CPU 0,
pipeline and narrow readers on CPU 1, tests and rebuild on CPU 2. These
activities overlapped on a shared virtual machine. Affinity does not remove
contention. Peak memory is fresh-process Linux peak RSS for standalone
readers and includes setup. No peak memory claim covers the whole search.

Ratios divide the first Astropy median by the candidate median. The same
calculation with the second Astropy sample gives the A/A control. Intervals
are percentile bootstrap estimates using 2,000 paired resamples of whole
rounds. A speed gain passes when the A/A point ratio is within 5% of unity,
the gain exceeds 5% and twice the A/A discrepancy, and the lower speedup
endpoint exceeds one. A 100× claim additionally requires a lower endpoint
of at least 100. Wide control intervals, the small number of rounds and
time-correlated load limit generalization. Stage times share the same
calls. No retry was used to replace a failed timing control.

Three of the eight standalone reader cases passed the timing control and
showed a speed gain. Both reads at 100,000 rows and the two-field read at
1,500,000 rows passed. The latter measured 14.69× (13.48× to 18.69×) with
395 MiB peak RSS for Rastropy and 961 MiB for Astropy. The two compressed
full-schema reads, both 500,000-row cases and the six-field 1,500,000-row
case remain inconclusive because the reference medians differed by over 5%.
The separate three-offset control measured 4.02× (3.74× to 4.84×). This
smaller gain illustrates how the supplied schema affects the cost of
reading the same three columns.

This supplementary workload earns zero downstream votes. The
[project-balanced profile](../../workflow-mix.md) still requires nine of
ten complete workflows. No project has qualified for 100× and the population
frequency of these calls is unknown.

## Recheck and reproduce

From the repository root, with the locked uv environment already prepared,
verify the retained reports without rerunning timed code.

```sh
o=docs/benchmarks/development218
(cd "$o" && sha256sum -c SHA256SUMS --quiet)
uv run --offline --locked --no-sync python -B "$o/verify.py"
uv run --offline --locked --no-sync python -B -m pytest -q "$o/test_verify.py"
node "$o/test_chart.cjs"
```

[Verifier](verify.py) checks sources, wheel, sdist, test results, journals,
input and output hashes, scientific invariants and bootstrap calculations.
It reads the [matching arrays](../development216/raw/arrays/sky_sdss_pipeline/medium/primary)
and [identical reader blobs](../development217/raw/arrays) from prior
experiments. [Capture](bundle.py) compared each newly produced blob with its
retained counterpart before sharing storage. This directory depends on
these siblings. [Source snapshot](sources.tar.gz) and [tests](tests.tar.gz)
record the implementation and repository tests used here.

For fresh measurements use a separate checkout at this revision with fresh
output directories and CPUs 0–2 available. The commands assume Linux x86-64,
CPython 3.12 and the locked dependencies. The [wheel](rastropy-0.13.0-cp312-cp312-manylinux_2_38_x86_64.whl)
requires glibc 2.38 or newer. A [source distribution](rastropy-0.13.0.tar.gz)
is provided for rebuilding. The drivers pin the tested native hash.

```sh
uv sync --locked
o=docs/benchmarks/development218
d=benchmark-results/catalog218
mkdir -p "$d"
uv pip install --offline --no-deps --target "$d/wheel-install" "$o"/*.whl
uv run --offline --locked --no-sync python -B -S "$o/campaign.py" survey
uv run --offline --locked --no-sync python -B -S "$o/campaign.py" simulated
bash "$o/composed.sh"
bash "$o/narrow.sh"
bash "$o/checks.sh"
bash "$o/compressed.sh"
bash "$o/extras.sh"
```

These commands run sequentially for portability within the pinned CPU set.
The original measurement streams overlapped as described above. The [full
suite launcher](full.sh) records a local Lightkurve environment and Kepler
fixture under /tmp, which are additional prerequisites for that exact
full-suite run. The independent audit requires neither. Run the timing
harness with assertions enabled. It refuses existing result files.
