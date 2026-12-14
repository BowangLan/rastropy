# Kepler-69 outlier rejection and typed global clipping

The installed Rust wheel ran inside [Lightkurve's Kepler-69 transit
tutorial](https://github.com/lightkurve/lightkurve/blob/3d79898eff31b261189bd936d4fad8d2f2e4610a/docs/source/tutorials/3-science-examples/exoplanets-identifying-transiting-planet-signals.ipynb).
All 17 code cells finished in both processes. The recorded arrays, text
and nine plots matched. This is a correctness replay. The observation
and serialization costs are outside the method benchmarks below. There
is no speed qualification for the whole notebook.

On 17 prepared light curves the public
[LightCurve.remove_outliers](https://lightkurve.github.io/lightkurve/reference/api/lightkurve.LightCurve.remove_outliers.html)
method and extraction of selected arrays took **337 ms in Astropy and
279 ms with Rastropy** at the median, a ratio of **1.21×** in the
confirmation run. Including
FITS reads reduced that ratio to **1.07×**, which was inconclusive. The
nine-round run was inconclusive for both. The confirmation was scheduled
after seeing high control drift in the initial run. Both runs are retained.

This work adds **zero** qualifying votes to the [ten-project
ledger](../../workflow-replay/execution-status.json). The [selection
method](../../workflow-mix.md) gives one vote per public analysis. It uses
the [Astropy user guide](https://docs.astropy.org/en/stable/index_user_docs.html),
the [Astropy project paper](https://arxiv.org/abs/2206.14220) and downstream
projects to select different uses. Equal project weights are an engineering
assumption. They have no measured relationship to how often individual
astronomers perform those tasks. The [API inventory](../../api-inventory.md)
still has 25 guarded and 17 partially accelerated entries out of 103. More
inputs qualify under existing entries.

A [fresh import audit](downstream-imports.json) scanned 256 explicit
imports in 49 files from the ten projects and found 141 distinct targets.
In the base environment 137 resolved under both prefixes, 116 to the
same Python object. In the [Lightkurve environment](downstream-imports-lk.json)
139 resolved, including two WCSAxes targets. The remaining two were
conditional legacy cosmology imports unavailable in the reference. All
ten projects import `astropy.units` in the sample. SkyCoord, Time, FITS
and WCS each appear in four. The [scanner](../../../benchmarks/downstream_imports.py)
does not execute downstream code. Its static counts include private
imports and omit dynamic imports and method calls. Resolution alone says
nothing about speed or behavior.

## Using it

```python
import lightkurve as lk
import rastropy

curve = lk.read("quarter.fits")
with rastropy.accelerate_sigma_clip() as clips, rastropy.accelerate_indexed_slicing() as labels:
    clean, rejected = curve.remove_outliers(return_mask=True)
print(clips.accepted, labels.snapshot())
```

Lightkurve retains its original method and calls the original Astropy
class. These scopes temporarily replace two private descriptors. Use
them on the main thread without concurrent patching. The notebook replay
also enters `accelerate_transit_search()`. Direct calls to
`rastropy.stats.sigma_clip` and `rastropy.stats.sigma_clipped_stats`
can use eligible floating-point Quantities or float32 arrays without
installing a scope. [Clipping contract](../../sigma-clip.md) ·
[Statistics](../../statistics.md) · [Indexed slicing](../../downsampling.md)

## Measurements

[Interactive results](timings.html) · [Recomputed metrics](AUDIT.json) ·
[Initial run](raw/initial) · [Confirmation](raw/confirmation)

### Confirmation · 21 rounds

| Input | Astropy ms | Rastropy ms | Ratio | Paired 95% interval | A/A | Peak MiB A / R | Result |
|---|---:|---:|---:|---:|---:|---:|---|
| Kepler prepared | 337.39 | 278.67 | 1.211× | 1.145–1.307 | 1.0058 | 240 / 244 | faster |
| Kepler + FITS | 2,062.23 | 1,935.33 | 1.066× | 1.024–1.121 | 1.0476 | 228 / 231 | inconclusive |
| Float32 · 100k | 9.20 | 3.99 | 2.306× | 2.074–2.549 | 1.0204 | 118 / 118 | faster |
| Float64 · 100k | 8.35 | 4.27 | 1.953× | 1.781–2.070 | 1.0385 | 119 / 120 | faster |
| Float32 · 1M | 83.31 | 35.04 | 2.377× | 2.060–2.536 | 1.0489 | 134 / 133 | faster |
| Float64 · 1M | 91.35 | 71.32 | 1.281× | 1.210–1.357 | 0.9614 | 144 / 148 | faster |
| Float32 · 10M | 2,067.82 | 727.25 | 2.843× | 2.768–3.007 | 0.9771 | 297 / 269 | faster |
| Float64 · 10M | 2,484.99 | 926.67 | 2.682× | 2.565–2.883 | 1.0214 | 374 / 422 | faster |

### Initial · 9 rounds

| Input | Astropy ms | Rastropy ms | Ratio | Paired 95% interval | A/A | Peak MiB A / R | Result |
|---|---:|---:|---:|---:|---:|---:|---|
| Kepler prepared | 356.62 | 325.16 | 1.097× | 0.842–1.257 | 0.9587 | 240 / 244 | inconclusive |
| Kepler + FITS | 2,059.78 | 2,142.79 | 0.961× | 0.844–1.138 | 0.9580 | 229 / 231 | inconclusive |
| Float32 · 100k | 8.64 | 3.78 | 2.284× | 2.066–2.365 | 1.0512 | 118 / 118 | inconclusive |
| Float64 · 100k | 8.56 | 4.32 | 1.980× | 1.588–2.887 | 1.0910 | 119 / 120 | inconclusive |
| Float32 · 1M | 80.83 | 40.78 | 1.982× | 1.505–2.296 | 0.9037 | 134 / 133 | inconclusive |
| Float64 · 1M | 127.21 | 84.14 | 1.512× | 0.979–1.913 | 1.0462 | 144 / 148 | inconclusive |
| Float32 · 10M | 2,235.46 | 610.49 | 3.662× | 2.945–4.272 | 1.0942 | 297 / 269 | inconclusive |
| Float64 · 10M | 2,592.42 | 889.37 | 2.915× | 2.390–3.075 | 0.9554 | 374 / 422 | faster |

All eight parity checks passed in both runs. Seven of eight confirmation
ratios qualified as faster. Only one did in the initial run. The
10-million-sample float64 path used more peak memory in both runs,
about 422 MiB compared with Astropy's 374 MiB. For float32, the
corresponding confirmation peaks were 269 and 297 MiB.

The first two rows of each run contain actual Kepler-69 observations. Each
uses the same 17 quarters, 65,031 input cadences and 324 rejected cadences.
The prepared case loads all data once before the timed region. The second
reads all 17 FITS files on every call, with normal operating-system file
caching. Both time scope construction, entry, exit, the original public
method, the returned removal mask and extraction of selected output arrays.
The benchmark requires 17 accepted clip calls and 17 or 34 accepted index
operations respectively, without fallback. Reading the FITS files also
slices the time index. A declined quarter invalidates a combined measurement.

The other six rows per run are generated count rates with units of electrons
per second. They exercise the direct function with bounds and a masked
result. The fixture generates normal samples at mean 47,000 and standard
deviation 9, adds 130 every 97th element and then assigns NaN every 701st.
Float32 uses FITS byte order, float64 uses native order. Both call
`sigma_clip(sigma=5.0, return_bounds=True)` under the same blanket
warning filter as Lightkurve. These are scaling experiments. They carry
no independent project weight and include no I/O or table copies.

The runner used CPython 3.12.16, Astropy 7.2.4, NumPy 2.5.5, SciPy 1.18.1,
Lightkurve 2.6.0 and Linux x86-64. Each case had its own process pinned to
CPU 0 with one library thread. Each round shuffled Astropy, an identical
Astropy control and Rastropy using seed 20261206. Imports, data generation,
storage comparisons and RSS workers are outside the timing loop.
Peak RSS is a single independent process peak per backend including setup.
The 3,072 MiB estimate screen is a preflight check. The first run used two
warmups and nine rounds with other development jobs on separate CPUs.
Confirmation used three warmups and 21 rounds after those jobs finished.
The host remained shared. Control drift, file caching and processor
frequency can influence these measurements.

Each speed ratio divides the Astropy median by the Rastropy median. A/A
compares the two Astropy medians. Intervals are percentiles from 2,000
paired bootstrap resamples of the rounds. A positive finding requires
A/A within 5% of one, a ratio differing from one by more than the greater
of 5% and twice the A/A deviation, and a 95% interval entirely above one.
The same rule applies in the opposite direction to a slowdown. For
example, the 1.066× FITS ratio has an interval of 1.024–1.121×. Its 4.76%
A/A drift implies a 9.52% minimum effect, which it misses.

An [exploratory cProfile trace](raw/hot2.log) of eight reference calls
on one 4,492-cadence light curve attributes 0.194 seconds cumulatively
to copying and 0.149 seconds to table slicing within 0.381 seconds of
profiled calls. Nested times can overlap. This trace helps identify a
cost that remains after native clipping. It is unsuitable for inferring
a speed ratio.

The notebook's captured reference process clocks provide a second
diagnostic. They time IPython execution including display generation but
exclude subsequent state serialization. In one reference pass, cell 11
(stitching, flattening and clipping) accounted for 3.29 of 59.92 seconds
of process time. Cells 15 and 32, which include the two transit searches,
accounted for 36.89 seconds. If every other cell retained its observed cost,
making all of cell 11 free would cap the gain at 1.06×. Even removing the
entire cost of all three cells would cap it at 3.04×. These are conditional
limits from a single CPU profile. Wall times, other datasets and altered
pipelines can have different cost shares.

A second [reference profile](raw/profile-cells.json) wraps just IPython's
cell executor in [cProfile](notebook/profile_cells.py). The two largest
Astropy entries by own time were the two `bls_fast` calls. The next three
were `aggregate_downsample` in cell 36, `SortedArray.replace_rows` in
that cell and configuration reads during FITS loading. A C extension's
time may be attributed to its Python caller. This is an instrumented
single execution. The [extra observations](profiled-extra.tar.gz) plus
the original output archive allow a fresh equality check against the
same candidate.

## Evidence and limits

* The [upstream input inventory](notebook/data.json) pins the saved MAST
  search table and 17 unmodified FITS products. The [acquisition
  record](../development209/raw/kepler69-acquisition209/result.json)
  preserves provenance. The [replay](notebook/replay.py) rejects
  unexpected Requests calls and uses the real cached data reader.
  Original notebook code and cell order are unchanged. Each role has its
  own IPython and plotting configuration in a fresh process. The
  reference process asserts that Rastropy was never imported.
* The [comparison](raw/notebook.json) covers 15,836 numeric array
  references, 539 distinct numeric blobs per role, 17 object array
  references, saved cell observations, display payloads, stdout and stderr.
  IPython clocks are excluded. The candidate accepted both transit
  searches, one clipping call on the stitched light curve and 21 index
  operations. Four index operations used Astropy because their owner or
  array fell outside the admitted domain. All three scopes restored.
  [Saved notebook observations](notebook-outputs.tar.gz) are deduplicated
  by SHA-256. Complete kernel state, arbitrary object graphs, live network
  responses and every side effect are unresolved.
* A [second fresh pair](raw/binned.json) used
  `accelerate_binning_pipeline(mean=True)` in place of the indexed
  slicing scope. This scope manages index relabeling itself. It reached
  two gap operations over 63,797 rows each, one for the default mean
  and one for Lightkurve's uncertainty calculation. Native mean
  preparation processed 21 column calls and 50,925 groups. The original
  reducers finish the means. Three default-mean inputs and one other
  reducer delegated, as did four index operations. All scopes restored
  and the same 17 cells and nine plots matched. This run contributes
  no timing claim. Its [additional saved observations](binned-extra.tar.gz)
  reuse the primary archive's unchanged payloads.
* In a [separate state comparison](observations.py), both roles agreed
  on all 25 columns, including masked storage, both Julian-date arrays,
  time formats, units, selected metadata, sorted index keys and row
  labels. Every returned array was checked against the corresponding
  original selection. Mutating returned flux, a mask and the OBJECT
  header left observed input state unchanged. The [receipts](raw/observed-state.json)
  include matching state digests and 34 accepted index calls. Calling
  removal separately on each quarter is a different operation from
  the tutorial's single removal after stitching and flattening.
* [Differential tests](../../../tests/test_quantity_clip.py) compare
  warning policy and registry changes, errors, fallbacks, state reuse,
  mutations, dtype, unit identity and bound bytes. [Additional vectors](differential.py)
  covered both byte orders across 1,536 combinations with 1,406 accepted
  calls, 130 reference fallbacks and no observed discrepancy. The
  [finite-domain argument](FINITE.md) concerns a restricted mean/std
  problem. General floating-point equivalence near all decision boundaries
  remains open, as do status flags, exact traceback locations and arbitrary
  third-party overrides.
* The [finite-domain comparison](raw/finite.json) passes all 26,244
  paired checks, with 23,352 native results and 2,892 calls delegated
  when a pass reaches zero variance. Each output mode and representation
  exercised all 6,561 ordered vectors. The integer decision proof relies
  on the arithmetic assumptions in [FINITE.md](FINITE.md).
* The [independent audit](verify.py) rebuilds synthetic NPY payloads from
  the seed using NumPy, checks the [observed NPY files](observed-outputs.tar.gz),
  verifies the recorded method outputs and original notebook snapshots,
  replays sample order and recomputes every median, control, interval and
  verdict. It never imports Rastropy. The [negative tests](test_verify.py)
  alter receipts, observations, durations, sample ordering, units, masks,
  bounds and notebook data. Capture flags and alias observations remain
  producer evidence. A digest alone cannot certify the producer.

## Verification and reproduction

An offline rebuild from the source distribution reproduced [all 48
package files](raw/rebuild.json) byte for byte, including the extension.
The original build checked 87 source inputs. The independent verifier
checks the archived benchmark revision (104 source files), wheel contents
and source distribution. The only Cargo metadata normalization is
Maturin's inferred README path. The comparison excludes wheel container
timestamps and distribution metadata. [Build log](raw/distributions.log) ·
[Rebuild log](raw/rebuild.log) · [Commands](raw/validation-commands.zsh)

The corrected [full Python run](raw/integrated.log) passed **10,295
tests** and 389 subtests with the optional Lightkurve environment available.
The [Rust suite](raw/rust.log) passed 133 tests. The [wheel subset](raw/wheel-recheck.log)
passed 2,814 checks and the [audit corruption tests](raw/verification-all.log)
passed all four tests. The subsets overlap the main suite. These counts
are separate measures.

The [first run](raw/full.log) had three failures. One fixture-builder
assertion lacked the new Kepler directory argument. Two tests expected
every BKJD or BTJD gather to delegate. The [updated tests](../../../tests/test_mission_epochs.py)
require native dispatch for a verified loaded module and fallback with
no implicit import when the module is missing. The [worker tests](../../../tests/test_benchmarks.py)
check both default and explicit directory forwarding. All 187 checks in
the affected files then [passed](raw/recheck.log). These changes were to
tests only. Both timing runs used the same library and benchmark revision.
The pinned Lightkurve environment warns about the optional oktopus
dependency. The replay does not exercise its target-pixel model.

The [wheel](rastropy-0.13.0-cp312-cp312-manylinux_2_38_x86_64.whl),
[source distribution](rastropy-0.13.0.tar.gz), [measured sources](sources.tar.gz),
[regression tests](regression-tests.tar.gz), [notebook environment](notebook/uv.lock)
and [file digests](SHA256SUMS) identify this snapshot. The package version
alone does not distinguish experimental builds. The measured source
snapshot includes the benchmark code, Rust, Python and lockfiles. Use
the repository root for the following commands.

```sh
D=docs/benchmarks/development214
B=$(mktemp -d)
(cd "$D" && sha256sum -c SHA256SUMS)
uv sync --locked
uv run --locked --no-sync maturin develop --release --locked
uv run --locked --no-sync python -B "$D/verify.py" > "$B/metrics.json"
cmp "$D/AUDIT.json" "$B/metrics.json"
uv run --locked --no-sync pytest -q tests/test_quantity_clip.py tests/test_kepler_clipping.py "$D/test_verify.py"
uv run --locked --no-sync python -B "$D/differential.py"
uv run --locked --no-sync python -B "$D/finite_domain.py" "$B/finite.json"
```

For the optional Lightkurve environment, use CPython 3.12 on Linux x86-64.
The saved notebook and product paths are relative to the checked-in
development209 record. Each new output directory must be fresh.

```sh
UV_PROJECT_ENVIRONMENT="$B/lk" uv sync --project "$D/notebook" --locked
PY="$B/lk/bin/python"
uv pip install --python "$PY" --no-deps --target "$B/pkg" "$D"/*.whl
K=docs/benchmarks/development209/raw/kepler69-acquisition209/mastDownload/Kepler/kplr008692861_lc_Q011111111111111111
"$PY" -B "$D/notebook/replay.py" --output "$B/notebook" --wheel "$D"/*.whl
"$PY" -B "$D/notebook/replay.py" --output "$B/binned" --wheel "$D"/*.whl --binning
PYTHONHASHSEED=0 MPLBACKEND=Agg "$PY" -s -B "$D/notebook/profile_cells.py" "$B/profiled" "$B/notebook"
export PYTHONPATH="$B/pkg:$PWD"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export RAYON_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 PYTHONHASHSEED=0
"$PY" -B "$D/observations.py" "$K" "$B/observations.json"
for tier in observed medium large super; do
    set -- --tier "$tier" --cases flux_clip32 flux_clip64
    if [ "$tier" = observed ]; then
        set -- --tier medium --kepler-dir "$K" --cases kepler_outliers kepler_outliers_io
    fi
    taskset -c 0 "$PY" -B -m benchmarks.run "$@" --repeats 21 --warmups 3 \
        --memory --max-memory-mib 3072 --allow-expensive --timeout 1200 \
        --output "$B/$tier.json" --events-dir "$B/events-$tier" \
        --parity-artifacts-dir "$B/arrays-$tier"
done
```

Replace CPU 0 if unavailable. The local [initial](raw/initial-command.zsh)
and [confirmation](raw/confirmation-command.zsh) commands record both
round counts. Timing results are machine-specific. Compare scientific
outputs before drawing conclusions about speed.
