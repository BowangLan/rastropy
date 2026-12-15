# Transit searches on Kepler-69 and ZTF

[Timing table](REPORT.md) · [Interactive results](results.html) · [Protocol](METHOD.md) · [Reasoning and limits](PROOF.md) · [Recorded processes](measurements.json)

## Running an analysis

Use the existing Astropy model. The scope also reaches calls inside
Lightkurve and prebound `power` methods.

```python
import numpy as np
import astropy.units as u
from astropy.timeseries import BoxLeastSquares
from rastropy import accelerate_transit_search

def find_dip(times, flux, flux_err):
    search = BoxLeastSquares(times, flux, dy=flux_err).power
    with accelerate_transit_search() as scope:
        result = search(np.linspace(1, 10, 2048) * u.day, [5, 10, 20, 40, 80] * u.min)
    return result, scope.accepted
```

For an existing file, use `uv run python -m rastropy --scope transit-search --audit search.py`.
The [transit guide](../../transit-search.md) specifies input limits, worker
selection and fallback. Only the fast method can use the native path.
The public result class, units, model, mask and statistics stay in Astropy.

Dense Kepler observations exercise the revised vectorized score bound.
Sparse survey visits exercise a different [Rust algorithm](../../../rust/src/bls.rs).
It records occupied phase bins and skips shifts that leave the window
unchanged. When durations are ordered, a set of observations present at
several widths needs just one score. The algorithm recovers the earliest
eligible duration and phase, even for equal scores. Grid points, bin
padding and sample accumulation order still follow Astropy.

## Lightkurve on Kepler-69

The [selected notebook](../development215/notebook/exoplanets-identifying-transiting-planet-signals.ipynb)
ran in 18 fresh processes. Every comparison matched across 17 cells,
15,836 numerical array references, 17 object arrays and nine plots per
process. Each accelerated process used Rust for both 10,000-period grids.
As in the earlier [Kepler-69 study](../development215/REPORT.md), the
accelerated replay also includes clipping and binning. The search cells
include plot generation. Neither clock isolates a single native kernel.

Across five timed rounds the median fresh process took 97.94 s with
Astropy and 62.36 s with Rastropy. The observed ratio was 1.57×
with paired 95% interval 1.41–1.65×. The two search cells together
took 41.83 s and 8.44 s, giving 4.96× with interval 3.83–5.69×.
**All three notebook timings were inconclusive.** The fresh-process
stock/control interval of 0.967–1.100 exceeded the preset ±5% band.
Full hidden state, live queries and other frontends remain unverified.
This contributes no qualifying [project vote](../../workflow-mix.md).

If both search cells took zero time, the median of the ten stock
process speedups would be 1.74× with all other costs fixed. This
calculation even removes the plots in those cells. A larger gain would
require reducing costs elsewhere in the notebook or its execution
environment. See the [calculation](report.py) and [timings](REPORT.md).

## Searching for short dips in ZTF light curves

Each public search computes a periodogram for one r-band source. We
also fit the peak model and compute its transit mask. The 32-source
batch contains 4,144 retained observations. Testing 2,048 periods and
five durations per source takes the reference through 5,173,903,200
window positions. Of the 65,536 source and period combinations, 61,930
meet the sparse criterion. This measures repeated evaluation on
sparsely sampled data. The study makes no claim of an eclipse discovery.

For 32 sources the median wall times were 28.56 s with stock Astropy,
9.01 s with the earlier Rust implementation and 0.96 s with this one.
The observed stock/Rastropy ratio was 29.73×, with paired 95% interval
26.98–31.88×. The two stock arms gave an interval of 0.942–1.116.
**No batch passed the control check.** For the same 32 objects, the
separate memory runs measured process peaks of 63.7 MiB for stock
and 66.1 MiB for the current implementation. Each is one observation.

In a [separate experiment](individual.json) we balanced the order of
288 calls on those same 32 stars. All recorded outputs agreed with
the batch. The [median per-star ratio](individual-summary.json) was
35.49×. Individual ratios ranged from 17.24× to 65.51×. The stock
interval of 0.913–1.056 again missed the control band. This follow-up
is inconclusive and measures a different quantity from batch throughput.

The survey cases have no project weight. The only selected project
here is the original Lightkurve notebook.

## Validation and reproduction

The [test records](compatibility.json) include the 56 original Astropy
BLS tests on both Python 3.11 with NumPy 2.4.6 and Python 3.12 with
NumPy 2.5.5. Both modes passed on each profile. For each profile
the differential tests compared 64,472 period trials, including all
seven returned arrays, and recorded 42 native declines. The same
output digest on both profiles is empirical evidence.

The [grid boundary test](../../../tests/test_transit_sparse.py) separately
checks 1,024 grids for each objective. It crosses the sparse cutoff by
one binary64 step, reuses scratch across repeated periods and varies
which input buffers are read-only. It also tests half-bin rounding and
subnormal fluxes. On the local Python 3.12 build, 2,046 calls matched all
seven arrays byte for byte. The other two had a period without a valid
model. Both delegated the entire call and matched the defined objective,
including negative infinity at the fifth period. Astropy leaves other
fields unspecified there. The [proof](PROOF.md) states the arithmetic
assumptions and remaining gaps.

The [runner](run.sh) uses a full clone, Linux, Rust, a linker and uv.
The first run fetches 17 FITS products from MAST and a ZTF tile of
about 247 MB. The [Lightkurve source](https://github.com/lightkurve/lightkurve/blob/3d79898eff31b261189bd936d4fad8d2f2e4610a/docs/source/tutorials/3-science-examples/exoplanets-identifying-transiting-planet-signals.ipynb)
is included under its [MIT license](../development215/notebook/LICENSE.lightkurve).
The original query is a saved search result. The
[fetcher](kepler_inputs.py) verifies each file before replay.
The runner can run for an hour or longer and needs several GB of disk.
Select `medium` for a shorter survey run, or `notebook` for the original
notebook alone. Set `ZTF_FILE` to a local tile to skip its download.

```bash
s=docs/benchmarks/development272
bash "$s/run.sh" notebook medium large super
```

For the archived series, no network or large data files are required
after setup. The test suite checks the compact timing and observation
records, including altered-control and missing-row tests. Rechecking
the full scientific payloads requires the raw local run directory.

```bash
s=docs/benchmarks/development272
uv sync --locked --extra benchmark-data --python 3.12
PYTHONPATH="$PWD" uv run --no-sync --locked python "$s/report.py"
uv run --no-sync --locked python -m pytest -q tests/test_transit*.py
node "$s/check_chart.mjs"
```

The [release algorithm](https://github.com/BowangLan/rastropy/commit/7c893463580d958e445da0f87c549bbc86d46ef3)
and [previous wheel](https://github.com/BowangLan/rastropy/commit/34ec8b1eace23553885a3880d6a54222f24544a6)
were built before timing. The
[survey checkout](https://github.com/BowangLan/rastropy/commit/d95ef98fef0cf184b43ae6ab769fb4c389ff2b24)
added the benchmark and Python 3.11 admission. The survey used the
unchanged Python 3.12 path. The [memory check](https://github.com/BowangLan/rastropy/commit/7a8d52c2c158019d9d3e59f1ee4870d427001db9)
and [individual follow-up](https://github.com/BowangLan/rastropy/commit/f7fc42994b0c6a196794e0d37634e45228f81cb7)
are separate experiments. Their results are excluded from the primary
batch timing intervals.
