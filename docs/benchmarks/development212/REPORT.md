# Masked photometry with Astropy tables

On a fixed sample of **166,475 real ZTF visits**, the original Astropy
analysis took a median 19.259 s. With Rastropy it took 45.206 ms, including
opening and closing the scope. The ratio was **426.0×** with a paired
bootstrap interval of **291.1–590.2×**. The same catalog took 53.037 ms with
a separate vectorized NumPy algorithm. The 1.17× comparison against that
algorithm is descriptive. Most of the gain against Astropy comes from
eliminating per-group Python and column construction work.

This is a warmed, in-memory grouping and median calculation. The scope
preserves the original Astropy Table class and both scientific columns.
It excludes download, file decoding, initial quality tagging and first-process
imports. A fresh Python process also pays an initial source parsing cost.
The [ten-project ledger](../../workflow-replay/execution-status.json) still
has **zero of ten** complete projects qualifying at 100×. Nine are required
by the selected [workflow mix](../../workflow-mix.md). Population coverage
and the popularity ranking of individual APIs remain unknown. This change
expands the domain of [entry 49](../../api-inventory.md). It adds no new
entry to that 103-item inventory.

## Public call

```python
import numpy as np
from astropy.table import Table
from rastropy import accelerate_tables

def summarize(observations: Table) -> Table:
    with accelerate_tables(aggregate=True):
        return observations.group_by(["objectid", "filterid"]).groups.aggregate(np.ma.median)
```

Here `observations` contains two integer keys and two float32 MaskedColumns
with magnitude units. The [callback contract](../../grouped-statistics.md#missing-visits)
also covers explicit masked sums, means, extrema, plain-column NaN-aware
reductions, mixed payloads and reference fallbacks. The [scope contract](../../accelerate-tables.md)
describes installation, ownership, alias behavior and restoration.

## Measurements

Each row uses seven randomized complete rounds after one warmup and
validation. A round includes two separate executions of the Astropy call,
Rastropy and a NumPy control. The ratio divides median Astropy wall time
by median Rastropy time. The middle 95% of 2,000 paired bootstrap draws
describes sensitivity to resampling these seven rounds. The 5% A/A screen
requires the median ratio of the two Astropy runs to lie between 0.95 and
1.05. A 100× screen additionally requires an interval lower bound of at
least 100. The [independent checker](verify.py) recomputes these screens.
The [interactive plot](timings.html) switches between the two comparators.

| Catalog | Astropy | Rastropy | NumPy | Time ratio and 95% interval | A/A ratio | Result |
| --- | ---: | ---: | ---: | --- | ---: | --- |
| [ZTF, initial](raw/original/result.json) | 17.481 s | 157.71 ms | 61.77 ms | 110.84× (85.24–120.03) | 0.9256 | Inconclusive |
| [ZTF, cached parsing](raw/reentry/result.json) | 19.259 s | 45.21 ms | 53.04 ms | 426.03× (291.06–590.17) | 0.9624 | Passes 100× |
| [100,000 visits](raw/matrix-medium.json) | 13.357 s | 16.07 ms | 33.88 ms | 831.19× (651.57–1070.71) | 1.0758 | Inconclusive |
| [1 million visits](raw/matrix-large.json) | 15.985 s | 345.40 ms | 450.68 ms | 46.28× (30.22–69.67) | 1.0829 | Inconclusive |
| [10 million visits](raw/matrix-super.json) | 40.927 s | 5.540 s | 8.913 s | 7.39× (6.62–8.55) | 0.9957 | Faster, below 100× |

Both published ZTF sample runs used the [same driver](original.py), source
selection, masks, method calls and seed. The first [cold parsing per scope](raw/original/result.json)
comparison failed the A/A screen. It remains in the report. Inspection of the
entry path identified repeated compilation and AST traversal of unchanged
source bytes. The [re-entry run](raw/reentry/result.json) uses a bounded
cache of immutable parse results and retains live binding and default
checks on every entry. Only the scope and the report reader differ between
the archived source snapshots. The cached work is the source analysis,
never the astronomical measurements. Warmups and all seven timed calls
still enter the context. Differences across runs can include shared-host
variation. The two runs alone cannot establish a causal effect size.

The generated series holds the source count at **10,000**, with 10, 100 or
1,000 visits per source. Each catalog shuffles integer IDs, uses two float64
payloads in Jy and masks the first generated flux per source. The uncertainty
column is ordinary. Each timed pipeline groups, reduces both payloads and
materializes the catalog. It uses the local Table API and switches backends
explicitly. Unlike the ZTF scope runs, these calls need no method installation.
The fixed source count holds callback count constant as visits increase.
Group count, visit cadence, input order and storage precision all matter.
Ratios cannot be extrapolated to a different survey or population.

The NumPy control lexsorts the same keys, counts valid rows per group,
compacts valid readings and batches equal lengths for NumPy axis medians.
Constructing the index, working arrays and output columns is timed. The
control uses the same units, names and metadata. The gate checks the result
and warnings separately. No second independent NumPy baseline was timed.
CPU affinity and numerical library thread counts were fixed. The virtual
machine was shared with validation jobs and other workloads pinned to
other logical CPUs. Neither affinity nor a passing A/A screen guarantees
stationary timings. A failed screen is inconclusive regardless of the ratio.

## Source selection and verification

[Astropy's table guide](https://docs.astropy.org/en/stable/table/operations.html)
uses repeated magnitude observations grouped by source. The
[masking guide](https://docs.astropy.org/en/stable/table/masking.html)
and [IRSA flag documentation](https://irsa.ipac.caltech.edu/docs/program_interface/ztf_lightcurve_api.html)
motivate the missing-visit variant. [Masci et al.](https://arxiv.org/abs/1902.01872)
describe the survey data processing and archive. These sources motivate
the workload but do not give its prevalence among astronomers.
The pinned reference behavior comes
from the installed packages, independently of changes to the online guide.

The [public DR24 Parquet shard](https://ipac-irsa-ztf.s3.us-east-1.amazonaws.com/ztf/enhanced/dr24/lc/hats/ztf_dr24_lc-hats/dataset/Norder=3/Dir=0/Npix=558/part0.snappy.parquet)
has SHA-256 `d062798eacd410cc29b60b172b1f714f78f19d4aa6ccf249f6a52329a577eb30`.
In row group 0 there were 2,483,883 original measurements. An object
row needs at least one usable visit. A usable visit has finite HMJD,
magnitude and error, positive error and zero catalog flags. This is a
benchmark policy. IRSA supports different bad-bit selections. The resulting
table retains **2,475,295 visits**, including **435,116** masked slots and
2,040,179 usable visits in 122,992 instrumental object and filter groups.
The IDs need not identify unique astrophysical stars across survey fields.

The complete [row-group gate](raw/events-ztf/ztf_catalog_masked/large/timing/events.jsonl)
passed with zero tolerance and no warnings. The three serialized numerical
catalogs are identical. That check took 288.16 seconds. The [worker](raw/ztf.json)
was [stopped during warmup](raw/ztf-stop.json) when this duration implied the
planned paired run would exceed its 1,800 s timeout. There is no timing
qualification for the complete row group. The interrupted attempt lacks
a post-timing identity check. A fresh [correctness-only run](raw/ztf-final.json)
on the installed wheel completed both identity checks and reproduced every
saved column across the three methods. It recorded one Rust grouping call
and two masked median calls. The [complete journal](raw/events-ztf-final/ztf_catalog_masked/large/timing/events.jsonl)
records completion separately from the interrupted run.

The separate timed [cohort](raw/reentry/design.json) selects 8,192
unique object and filter tuples uniformly without replacement from the
sorted eligible tuples using seed 20261212. It keeps all their retained
visits in original order, including 29,625 masked slots. The driver checks
source, binary and input identities, payload and mask hashes, class identity,
descriptor restoration, warning equality and actual Rust calls during
validation. Pre-selection is outside the clocks. The archived driver and
sampled input hashes make the subset reproducible without distributing
the survey file.

An earlier [medium attempt](raw/medium.json) emitted all rounds, but its
coordinator rejected the new numeric table artifact type. No ratios from
that attempt enter the table. A [second launch](raw/fixed-medium.json)
stopped before repeating the same reader failure. The updated reader
requires bound arrays, masks and fill values. Tests for missing or corrupted
parts accompany it. Matrix reports use fresh directories. The verifier
compares every saved table descriptor and numerical content hash across
Astropy, Rastropy and NumPy, including masks, hidden payloads and units.
It checks the original timing order, measures, source inventory and native
wheel identity. The arrays alone cannot reconstruct allocator state, alias
relationships or Python callbacks.

## Verification results

The Rust suite passed [127 tests](raw/rust.log) and strict Clippy. The
installed wheel passed [1,633 focused checks](raw/wheel-tests.log).
The [build](raw/distributions.log) verified 85 files in the source distribution.
An independent [rebuild](raw/rebuild.log) from the archive reproduced
[all 47 wheel package files](raw/rebuild.json). The x86-64 release extension
has SHA-256 `c0670063ec9e2939208082bc3f35d44b8d4c38a211d25a064530f25ba0569f4d`.
An isolated [960-test run](raw/admit.log) checked the new extension and
host math-library pair before admitting it to the existing global MAD
guard. Untested combinations still delegate.

The [191 missing-value tests](raw/missing.log) compare independent
Astropy inputs, exact output storage and subsequent state. Another
[40 checks](raw/boundaries2.log) cover finite enumerations, warning
conversion and unusual strides. Six [initial layout tests](raw/boundaries.log)
stopped at a fixture assertion because inserting a column copied its mask.
The corrected fixture installs the strided mask on both inputs after
insertion. The [source-cache checks](raw/scope.log) exercise changed
bytes at equal path, size and modification time as well as live defaults.
The [receipt tests](raw/new-tests.log) include corrupt data descriptors.
Test sets overlap. Their counts should not be added.

The [final integrated suite](raw/full-final.log) recorded 9,218 passing
tests, 389 passing subtests and **two failures**. The legacy time-series
test could not establish a nonzero x87 history pointer before calling the
guard. The coordinate test saw two stores and zero hits. It stopped at
the cache-hit assertion before comparing coordinates. A separate
[strict wheel check](raw/strict.log) passed the coordinate check and two
guard modes. The legacy precondition failed again.

The [coordinate probe](coordinate_witness.py) compares output bytes even
when a cache entry cannot be reused. In [128 pairs](raw/coordinate-witness.json)
on the installed wheel, all 256 transformations matched Astropy in sky
coordinate and frame classes, angle types, units, shapes, dtypes and
azimuth and altitude bytes. All 107 pairs with matching state keys had a
hit. The 21 pairs with differences in the x87 history region had two
misses each. Eleven of the latter pairs were ordinary transformations.
Ten included an explicit long-double operation between requests.
The cache requires a complete matching state key. This provides a mechanism
for a legitimate miss. The failed integrated test did not capture both
keys, so the explanation for that particular miss remains unconfirmed.
No cache key or strict assertion was relaxed.

The [earlier x87 discrepancy](../development211/REPORT.md) also appeared in
the [integrated run](raw/full.log) in pipeline mode. The saved environment
key differed at byte 22. A separate [wheel check](raw/wheel-followup.log)
failed to establish a nonzero history pointer in legacy mode before the
guard call. Neither failure was removed. A [guard witness](raw/guard-witness.json)
recorded all 384 immediate guard comparisons equal in that run. A
[standalone C control](fenv_control.c) seeded a real x87 instruction and
compared the full GNU x86-64 floating-point environment without loading
Python, NumPy or Rastropy. In [4,096 observations](state-check.json),
534 of 1,024 integer-loop pairs changed history bytes, including 25 with
no counted thread switch. All adjacent pairs and all explicit restoration
pairs matched. These observations demonstrate an independent source of
variation on this host. The cause of either individual failure and universal
ambient state preservation remain unresolved. No state bytes were masked
out of the tests.

## Run locally

Use the [CPython 3.12 Linux x86-64 wheel](rastropy-0.13.0-cp312-cp312-manylinux_2_38_x86_64.whl)
on glibc 2.38 or later or build the [source distribution](rastropy-0.13.0.tar.gz)
with Rust and a C linker. The package retains the project's 0.13.0
development version. Use the [checksums](SHA256SUMS) to distinguish builds.
Nothing was published to a registry.

```sh
uv sync --locked --python 3.12 --extra benchmark-data \
  --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
D=docs/benchmarks/development212
uv run --locked --no-sync python "$D/verify.py"
uv run --locked --no-sync python "$D/state_check.py"
uv run --locked --no-sync pytest -q tests/test_grouped_missing*.py \
  tests/test_table_scope*.py tests/test_catalog_artifacts.py tests/test_ztf_workloads.py
cargo test --locked
```

The [two source inventories](source-snapshots.tar.gz) contain the 100
hashed paths per benchmark revision. The recorded command logs use the
original machine's paths. For new runs choose a fresh directory. With the
shard downloaded to the indicated path, use the following from the project root.

```sh
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1 PYTHONHASHSEED=0
Z=benchmark-results/inputs/ztf-dr24-npix558.parquet
B=benchmark-results/photometry-repeat
mkdir -p "$B"
taskset -c 1 uv run --locked --no-sync python "$D/original.py" "$Z" "$B/observed"
taskset -c 1 uv run --locked --no-sync python -m benchmarks.run \
  --cases ztf_catalog_masked --tier large --ztf-parquet "$Z" --ztf-row-groups 0 \
  --allow-expensive --gate-only --timeout 1800 --output "$B/gate.json" \
  --parity-artifacts-dir "$B/gate-arrays"
for tier in medium large super; do
  case "$tier" in
    medium) n=10 ;;
    large) n=100 ;;
    super) n=1000 ;;
  esac
  taskset -c 0 uv run --locked --no-sync python -m benchmarks.run \
    --cases epoch_catalog_masked --tier "$tier" --epochs-per-source "$n" \
    --repeats 7 --warmups 1 --max-memory-mib 3072 --timeout 1800 --allow-expensive \
    --output "$B/$tier.json" --events-dir "$B/events-$tier" \
    --parity-artifacts-dir "$B/arrays-$tier"
done
```

Adjust affinity to the CPUs available on the test machine. The memory
estimate used by the runner is a preflight check. It does not enforce a
kernel memory cap. For the optional independent C observation on a
compatible x86-64 GNU system, build with `cc -O2 -std=c11 -Wall -Wextra
-Werror "$D/fenv_control.c" -lm -o "$B/fenv_control"` and run the binary,
redirecting its CSV to a fresh file. The Python probe takes
`--output "$B/guard-witness.json"` and records full images and switch counts.
