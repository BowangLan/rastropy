# Collecting measurements on the original Astropy Quantity class

**One workload cleared 100× twice.** Collecting 524,288 existing scalar
measurements in alternating Jy and mJy into a single Jy array took 47.2 ms
with the scope and 5.89 s with Astropy. A separate 19-round experiment with
fresh catalogs confirmed the speedup. The lower endpoints of the two 95%
intervals were 100.18× and 101.74×. The two runs measure one operation.

**Keep numeric inputs in arrays when possible.** In the repeat experiment,
the vectorized Astropy control took 2.30 ms, about 20.5 times faster than
collecting the prebuilt objects with Rastropy. Conversion of existing
heterogeneous objects and vectorization of an original column have distinct
starting points. The control assumes unit assignments are already known.

**The integrated suite failed.** One time-series guard assertion failed out
of 10,966 tests, with all 389 additional subtests passing. The strict
validation command exits with status 1. See [the state evidence and test
scope](PROOF.md). Treat the wheel as a development build.

[All results and memory](METRICS.md) · [Using the scope](../../quantity-collection.md) ·
[Audited values](AUDIT.json) · [Interactive timings](timings.html)

## Relevance to astronomy

The [direct-call survey](../development218/DIRECT.md) counted 76 Quantity
constructor sites across eight of ten projects. This made Quantity the
most widespread directly invoked Astropy target in those files. Static
occurrences do not tell us how many use lists, how often they execute or
how much observing time they represent. [Astropy's Quantity guide](https://docs.astropy.org/en/stable/units/quantity.html)
covers unit-bearing arrays and arithmetic. The
[Astropy collaboration paper](https://arxiv.org/abs/2206.14220) and
[workflow selection](../../workflow-mix.md) give the wider context.
The installed Astropy 7.2.4 implementation controls the differential tests.

The [Reproject implementation](https://github.com/astropy/reproject/blob/642008f8454b7dc93a494b07650ea571b086d18a/reproject/mosaicking/_wcs_helpers.py#L202-L222)
collects resolutions when selecting an output sky projection. We timed its
original `find_optimal_celestial_wcs` on eight M17 image geometries.
Three operations used the new path on each accelerated call. **The effect on
the complete WCS selection was inconclusive**, with a median of 1.12×
and a 95% interval spanning one. Reprojection, image combination and
plotting are outside this timer.

The [inventory](../../api-inventory.md) now lists 28 directly guarded, 17
partial and 58 reference entries. A direct guard may apply to just one
argument pattern. The [project ledger](../../workflow-replay/execution-status.json)
still gives **0 of 10** projects a qualifying speed result against a target
of 9. This is an engineering sample. It cannot estimate the fraction of all
astronomers or the fraction of calls accelerated.

## What is timed

* **SDSS** uses the complete [DR7 quasar catalog](https://classic.sdss.org/dr7/products/value_added/qsocat_dr7.php)
  from the [archived file](../development210/inputs/sdss-dr7qso.dat.gz).
  All 105,783 right ascensions are converted from degrees to radians.
  One timer starts with individual quantities. The other starts with the
  numeric column and includes making the list. Reading the file is outside
  both timers. The latter comparison failed the A/A stability screen.
* **Flux** uses seeded lognormal float64 photometry in alternating Jy and
  mJy, with 16,384, 131,072 and 524,288 prepared objects. **Spectra** stacks
  4,096 × 64, 32,768 × 64 and 131,072 × 128 float32 values, one Quantity
  per spectrum. These are generated workloads. Every case has a control
  starting with the raw array. The [workload code](../../../benchmarks/quantity_collection.py)
  defines the exact layouts and operations.
* **M17** starts each role with fresh shapes and WCS objects from the
  [eight recorded FITS inputs](../../workflow-replay/reproject-m17-gzip10/source-index.json).
  [The driver](m17.py) checks unchanged input headers, identical output
  header, shape 2,201 × 1,800 and the exact two sky coordinates at each
  of 4,096 pixels after every call. FITS decoding and initial WCS setup
  are excluded. This uses Reproject 0.21.0.
* **Flux repeat** uses a [separate driver](confirmation.py), seed 20261213,
  and new data and Python objects for each paired round. Preparation remains
  outside the timer. All 80 results including warmup are checked against
  the expected array. The recorded [plan](raw/confirmation/plan.json)
  and [samples](raw/confirmation/records.jsonl) retain the order and hashes.
  This is a same-host replication selected after the first run.

## Measurement design

The [primary driver](campaign.py) uses the installed release wheel with
CPython 3.12.16, NumPy 2.5.5 and Astropy 7.2.4 on Linux x86-64. CPU affinity
is 0 for the matrix and 1 for each supplement. Common thread limits are
one. CPU pinning on this shared three-CPU host cannot exclude contention.
Every candidate call includes entering and leaving the scope. Each main
case first compares actual outputs and preserves the parity records, then
runs a warmup and nine paired rounds, seven at super scale. Reproject uses
31 rounds and the repeat uses 19. Roles include two calls to unmodified
Astropy, one scoped call and, where applicable, the numeric control.
The timed order is shuffled with seed 20261206 except for the repeat.
Fresh processes measure peak resident memory for the main cases only.

We divide the median reference time by the median candidate time. Intervals
resample whole rounds with replacement 2,000 times, using the 2.5th and
97.5th percentiles. A speedup needs at least five rounds, the ratio of
reference medians within 5% of one, a gain above 5% and twice the observed
reference discrepancy, and the lower interval endpoint above one.
A 100× finding also requires the lower endpoint to reach 100. Four of the
eight primary cases cleared the speed screen, one reached 100×, and four
failed A/A. All results are shown, including failed screens. Wide control
intervals, a small number of rounds and selection among multiple cases
limit inference. There is no multiple-testing adjustment or population
estimate. No slower sample was selectively discarded.

## Verify and reproduce

From the repository root in the locked environment, run

```sh
o=docs/benchmarks/development219
(cd "$o" && sha256sum --quiet -c SHA256SUMS)
uv run --offline --locked --no-sync python -B "$o/verify.py"
uv run --offline --locked --no-sync python -B -m pytest -q "$o/test_verify.py"
uv run --offline --locked --no-sync python -B "$o/verify.py" --require-green
```

The first audit checks evidence consistency. The last command additionally
requires successful test runs and currently fails. [The verifier](verify.py)
uses NumPy and the standard library. It reads SDSS fields independently by
byte offset, reconstructs expected values, checks complete result bytes and
layout metadata, checks event sequences, then recomputes statistics. Shared
NPY blobs for the numeric controls are retained once after comparing both
files. The [bundle script](bundle.py) preserves the original manifests.
A receipt detects inconsistencies in the stored runs. Replaying the test
programs is necessary to independently establish their behavior.

For new timings use an empty benchmark output directory in a clean checkout
of this revision. The recording scripts refuse to overwrite existing runs.
Use an x86-64 Linux environment compatible with the
[CPython 3.12 wheel](rastropy-0.13.0-cp312-cp312-manylinux_2_38_x86_64.whl).
The wheel version is also used by other development snapshots. Check the
hash in `AUDIT.json`.

```sh
uv sync --locked
o=docs/benchmarks/development219
d=benchmark-results/quantities219
mkdir -p "$d"
uv pip install --offline --no-deps --target "$d/wheel-install" "$o"/*.whl
uv run --offline --locked --no-sync python -B -S "$o/campaign.py" survey
uv run --offline --locked --no-sync python -B -S "$o/campaign.py" simulated
export PYTHONPATH="$PWD/$d/wheel-install" PYTHONHASHSEED=0
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
taskset -c 1 uv run --offline --locked --no-sync python -B "$o/confirmation.py"
```

For the optional M17 supplement use a separate environment with Reproject
0.21.0 and the versions above. The original executable lived at
`/tmp/rastropy-reproject-m17-profile09/.venv/bin/python`. Set `M17_PYTHON`
to that interpreter or an equivalent one, then run
`taskset -c 1 uv run --offline --no-project --python "$M17_PYTHON" python -B "$o/m17.py"`.
The script checks the precise Reproject source digest before execution.

[Source bundle](sources.tar.gz) · [Tests](tests.tar.gz) ·
[Source distribution](rastropy-0.13.0.tar.gz) · [Build](dist.sh) ·
[Rebuild](rebuild.sh) · [Checksums](SHA256SUMS)
