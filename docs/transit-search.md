# Transit searches with original Astropy objects

`rastropy.accelerate_transit_search()` routes both fast objectives of
`BoxLeastSquares.power` through Rust. It also applies when
`BoxLeastSquares.autopower` builds the trial grid. The scope works with previously imported
Astropy classes, prebound methods and calls from Lightkurve. It leaves validation,
median subtraction, time conversion, units, the results class, plotting and
transit masks to Astropy.

```python
import numpy as np
from astropy.timeseries import BoxLeastSquares
from rastropy import accelerate_transit_search

t = np.arange(0, 90, 0.02)
flux = 1.0 - 0.01 * ((t % 3.25) < 0.15)
power = BoxLeastSquares(t, flux).power
with accelerate_transit_search() as scope:
    result = power(np.linspace(1, 20, 1000), [0.1, 0.15, 0.2], objective="snr")
print(result.period[np.argmax(result.power)], scope.accepted, scope.restored)
```

The scope is single-use and requires main-thread entry and exit. It temporarily
wraps the private `methods.bls_impl` binding. Other threads, independent contexts,
the slow method, disabled acceleration and unsupported inputs use
Astropy. A copied context inherits the opt-in while the scope is active. A
prebound private helper bypasses it. Nested entry is rejected. Exit restores
the binding on normal return or exceptions and refuses to overwrite a foreign
replacement. Reflection can observe the temporary wrapper. Use
`rastropy.use_backend("astropy")` to select the original implementation.

**ARM64 users** should check the [same-host comparisons](benchmarks/arm_timeseries/README.md)
before running a survey. The original implementation could return
different results from Astropy on Linux and macOS ARM64. The new
scalar path matches the four fused arithmetic operations in the
identified Astropy wheels. Unknown ARM64 binaries and unsupported
floating-point settings delegate. The published one-CPU timings
come from Linux x86-64.

## Workers and state

Omit `objective` for Astropy's likelihood default, or select `"likelihood"`
or `"snr"`. Pass `workers=1` to keep a search serial. An explicit limit
must be a Python integer from 1 to 8. The default `None` uses up to eight
workers, respecting positive limits from `OMP_NUM_THREADS` (first entry)
and `RAYON_NUM_THREADS` at scope entry. Explicit limits override those
environment hints. All modes also respect available parallelism, trial
count and a combined 64 MiB limit for bin and phase-index workspaces.
The memory limit excludes shared input copies, thread stacks and outputs.
Grids with fewer than a million sample-period pairs stay serial.

The counters `scope.accepted` and `scope.declined` count decisions at the
hook. `scope.last_workers` reports actual use by the last accepted call
and resets to zero on a hook decline. Calls that never reach this hook,
including the slow method and most public validation failures, leave
these counters unchanged. `scope.restored` confirms normal restoration
of the private binding.

To see why a call declined, use `capture_dispatch(details=True)`
or [run with `--explain`](scripts.md#why-did-astropy-handle-this-call).
The report checks the arrays after Astropy has prepared them. A
numeric or grid decline can occur in any block.

## Large period grids

One call to `power` can search millions of trial periods. Rastropy takes
a snapshot of the prepared inputs and processes consecutive blocks of at
most 100,000 periods. The same durations, observations and weights apply
to every block. Results go directly into seven independent NumPy arrays
in the original order, including repeated periods and ties. The scope
counts the whole call once. `last_workers` is the largest number of workers
used in any block. If a block declines, Rastropy discards all partial
output and passes the entire request to Astropy.

Allow 56 bytes per trial for the seven float64 outputs alone, plus the
input snapshot, Astropy arrays and native workspace. For 6,570,001 periods
the outputs occupy about 351 MiB. The [repeated eclipse searches](benchmarks/eclipse_grid/README.md)
measure peak memory and time on two injections and a ZTF binary. The
[first experiment](benchmarks/keller-bls/README.md) explains the input selection.
The [33-binary comparison](benchmarks/bls_screen/README.md) ran both
period ranges on observed data. Astropy took 197.86 CPU minutes
and Rastropy took 19.81, including input, grid preparation and peak
selection. The [folded light curves](benchmarks/keller_sample/README.md)
show where the first peak missed a published period.
The [frequency rounding comparison](benchmarks/bls_precision/README.md)
shows why replacing the input periods with a rounded grid can change
the fitted eclipse even when the total number of period matches
stays the same.

## Numerical domain

The native route targets Astropy 7.2.4 and NumPy 2.4.6 or 2.5.5. The checks apply to
the **prepared** arrays passed by Astropy after its public input handling.

- The five vectors must be plain, aligned, contiguous, native float64 arrays.
  The 32 to 2,000,000 samples must have matching time, flux and weight lengths.
- Relative times include zero and lie in [0, 10⁷]. Absolute centered flux is
  at most 10³⁰. Each inverse variance lies in [10⁻²⁰, 10³⁰].
- The grid contains at least 8 periods, up to the signed C `int` limit
  of Astropy's binding, and 1 to 32 durations. Durations
  lie in [10⁻⁶, 10⁶] in the model's time unit. Oversampling ranges from 1 to
  64. Each period exceeds every duration and spans at most one million fine
  bins. All numerical inputs must be finite.
- If no valid transit window exists for any trial, the whole request returns
  to Astropy. In this case some fields of its C result may be unspecified.

### Trials without a valid fit

With daily sampling and a one-day period, every observation can land
at the same phase. If no eligible box has points both inside and
outside it, Astropy 7.2.4's fast method leaves the power at `-inf`.
Rastropy delegates the **whole grid** in this case. Use
`np.isfinite(result.power)` before interpreting fitted quantities.
If no trial passes that check, there is no winning fit.

The [Astropy wrapper](https://github.com/astropy/astropy/blob/v7.2.4/astropy/timeseries/periodograms/bls/_impl.pyx)
allocates uninitialized arrays. Its [fast kernel](https://github.com/astropy/astropy/blob/v7.2.4/astropy/timeseries/periodograms/bls/bls.c)
writes the six fitted fields only when it finds a better box. At a
trial with no fit, those fields have no defined values even across
two unmodified calls. The [wheel check](../scripts/check_timeseries_wheel.py)
compares every period and power, checks the layout and compares every
defined fit byte for byte. It also requires the expected delegation
and restoration of the original binding.

## Correctness argument and limits

The [reference C algorithm](https://github.com/astropy/astropy/blob/v7.2.4/astropy/timeseries/periodograms/bls/bls.c)
folds timestamps into phase bins and scores each dip by likelihood or depth divided by its uncertainty. Rust
copies the input before releasing the GIL. It precomputes weighted flux once
and sums each bin in the same sample order. The grid starts at index one.
The reference padding starts **at** the ceiling of period divided by bin width.
Forward writes matter when that ceiling equals the oversampling factor.
The cumulative sums preserve the original left-to-right order.

The worker with index j processes periods j, j + workers, and so on,
using a private grid. Reassembling the outputs by the same quotient and
remainder restores the input order, including duplicate periods. A worker
decline discards the entire native result. No sample reduction spans workers.
The seven returned arrays are independent even when two fields are equal.

The observations in the fitted phase bins can differ from the ones
returned by `model.transit_mask`. Both implementations preserve this
distinction. The [five-point example and independent replay](benchmarks/weighted_bls/BOXES.md)
show how boundary and phase-wrap effects changed one point each on
four of the 33 selected ZTF peaks.

### Sparse and dense phase grids

Rust chooses a representation for each trial period. For nonoverlapping
padding and up to 32,768 phase bins, a two-level bitmap records occupied
bins when there are at least eight bins per sample. For larger grids,
32 or more bins per sample trigger sorting of occupied positions.
Both paths visit bins in order and skip stretches of identical windows.
Other periods use a dense array.
For nondecreasing widths, the same sample interval can also be shared
across durations. Ties select the same duration and phase as the original
loop. Unsorted widths and clusters with too many candidate intervals
use two moving cursors instead. The public API and grid stay unchanged.

On Linux x86-64 with AVX2, sparse grids with 32 to 256 samples can
use [a four-lane search](benchmarks/development355/README.md) when
the weighted signal is nonzero and two or more rounded widths are
nondecreasing. Rust sorts packed phase and row numbers, keeps the
original summation order within each bin and tests four end positions
at once. All surviving windows use the scalar objective. Ties prefer
the shortest eligible width and then the earliest start. Exceeding
the work budget restarts the original sparse calculation. The
[proof notes](benchmarks/development355/PROOF.md) distinguish
the sorting and index arguments from the numerical comparisons.

On Linux x86-64 the workers check the floating-point environment.
AVX2 computes bounds around cycle and bin indices. If either decision
is ambiguous, all four lanes repeat the divisions in the reference order.
Dense grids accumulate two groups of four in input order. A quadratic
bound screens up to 16 windows together on dense AVX2/FMA grids.
Survivors retain the reference order. The sparse traversal
for sorted widths uses the positive part of the residual before looking
up the first feasible duration. It restarts with the two-cursor scan
if it visits more than twice the product of prefix count and duration
count. The scalar path computes each surviving score and handles tails.

After an [initial sample](benchmarks/bls_wide/README.md), we tested
AVX-512F against AVX2 on the [complete period grids](benchmarks/bls_complete/README.md)
for 33 binaries. With reported errors, CPU time fell from 23.17 to 21.17
minutes for likelihood and 23.46 to 21.77 for depth SNR. The equal-weight
settings stayed below the 5% threshold. The
[source build](benchmarks/bls_dispatch/README.md) uses AVX-512F for
eligible weighted searches on Linux x86-64 with Rust 1.89 or newer,
AVX2, FMA and AVX-512F available. The published `730d964` preview
wheels keep the AVX2 path on these machines.

For dense searches with unit weights and at least four durations,
a second filter can skip windows that cannot tie or beat the current
best fit. The [likelihood](benchmarks/bls_screen/PROOF.md) and
[depth signal-to-noise](benchmarks/snr_screen/PROOF.md) objectives
use different bounds. The filter uses binary32
for a conservative bound on centered prefix differences. Periods,
observation times, bin membership, candidate scoring and tie breaking
retain the original precision and order. This path requires at most
8,192 samples and dense bins each, and a maximum absolute prepared
flux in [10⁻⁸, 10⁸]. Other inputs keep the previous search paths.

The [ARM64 implementation](benchmarks/arm_bls/PROOF.md) in the source
tree uses NEON to compare squared bounds. It keeps the fused time
fold of the supported Linux and macOS Astropy wheels. The
[comparison protocol](benchmarks/arm_bls/METHOD.md) checks the current
code and the earlier time-series wheel separately. The Linux x86-64
implementation uses AVX2 and FMA. Compared with `282d7c7`, the
[likelihood filter](benchmarks/bls_screen/REPORT.md) made the complete
33-binary job **1.53× faster**, including dense and sparse searches.
That result applies to the likelihood study's builds.

The signal-to-noise filter is available in the current source build.
The two methods optimize different quantities and can choose different
durations even at a fixed period. Pass `objective="snr"` to Astropy
and use the same argument inside the scope. Reading `depth_snr` from
a likelihood fit only measures the depth significance of the window
that won under likelihood. See the [paired recovery study](benchmarks/bls_objective/METHOD.md).
The default remains `objective="likelihood"`.

### When exposures have different uncertainties

Pass the uncertainties to Astropy when constructing the model. The
same line of Python runs with either implementation.

```python
model = BoxLeastSquares(t, flux, dy=flux_error)
with accelerate_transit_search(workers=1):
    fit = model.power(periods, durations, objective="snr")
```

Astropy computes `1 / dy**2`. Changing `dy` can change which eclipse
wins. To compare speeds, keep the uncertainties and objective fixed.
On [33 ZTF binaries with reported errors](benchmarks/weighted_bls/README.md),
the same weighted likelihood calculation took 210.71 CPU minutes with
Astropy and 23.40 with Rastropy. The weighted SNR comparison took
376.50 and 23.20 CPU minutes. Both libraries selected the same periods.

The current source build can screen dense windows with nonuniform
weights on Linux x86-64 with AVX2 and FMA, and on supported ARM64
builds with NEON. The filter requires at least four durations, at
most 8,192 samples and 8,192 dense bins including padding, a maximum
absolute centered flux in [2⁻¹⁶, 2¹²], total weight in [1, 2²⁶] and
no weight smaller than 2⁻¹⁸ of that total. Other supported searches
retain their existing algorithms.

The [weighted bound](benchmarks/weighted_bls/PROOF.md) accounts for
roundoff in both sides of the window. In particular, the remaining
weight outside a dip can round to zero in binary32 and still be
positive in binary64. The filter then leaves that case for the
original scorer. It never substitutes rounded weights in a fit.

### Further correctness evidence

See the [Kepler and ZTF comparison protocol](benchmarks/development283/METHOD.md),
the [folding, traversal and sign arguments](benchmarks/development283/PROOF.md),
the [observed effect of rounding on transit times](benchmarks/development283/PARITY.md),
the [sparse filter and block proofs](benchmarks/development278/PROOF.md),
the [original proof and assumptions](benchmarks/development272/PROOF.md) for both
representations and the [previous filter](benchmarks/development215/PRUNING.md)
for the underflow counterexample that motivates the cutoff.
Compiler transformations, other hardware, floating-point status
flags, allocation failure timing, tracing, concurrent mutation and arbitrary
hidden state remain open. Reference equivalence for all admissible arrays
has not been established.

## Reproducing the generated searches

Use a release build in the locked uv environment. The fixture has irregular
cadences, variable uncertainties, an injected periodic dip and the six duration
values from [Lightkurve's public transit example](https://lightkurve.github.io/lightkurve/tutorials/3-science-examples/exoplanets-identifying-transiting-planet-signals.html).
Each timed candidate is serial and includes scope construction, entry, the
public method and exit. Both roles include conversion to the output mapping. Fixture creation is outside the clock. Each role returns a plain
mapping with every result field so the artifact writer preserves the arrays.

| Tier | Samples | Periods | Sample-period pairs |
| --- | ---: | ---: | ---: |
| medium | 100,000 | 256 | 25,600,000 |
| large | 1,000,000 | 1,024 | 1,024,000,000 |
| super | 2,000,000 | 4,096 | 8,192,000,000 |

```sh
uv run --locked --no-sync python -m benchmarks.run --cases transit_search transit_search_snr \
  --tier medium --repeats 12 --warmups 1 --timeout 1200 \
  --output benchmark-results/transit-medium.json
uv run --locked --no-sync python -m benchmarks.run --cases transit_search transit_search_snr \
  --tier super --allow-expensive --gate-only --timeout 1200 \
  --parity-artifacts-dir benchmark-results/transit-super-arrays \
  --output benchmark-results/transit-super.json
```

Use a fresh artifact directory for each run. Omitting `--gate-only` enables
the timed matrix. The super grid can take much longer than a single correctness
comparison. Use `--timeout` to set the budget for that matrix. Huge and extreme
tiers exceed the current native sample limit and serve as fallback controls.

The [four-way comparison](benchmarks/development278/README.md) measured
the whole Lightkurve notebook and three ZTF batch sizes against two
independent stock controls and the previous release build. It also
checks both objectives on the real prepared inputs.

The [earlier Kepler-69 and ZTF study](benchmarks/development272/README.md)
checks the current Rust implementation on a full Lightkurve tutorial
and on sparse r-band light curves. Its [proof and limits](benchmarks/development272/PROOF.md)
cover the phase bins skipped by the sparse algorithm, exact first-maximum
selection and the assumptions behind the vectorized dense search.

The [earlier measurements](benchmarks/development215/REPORT.md) include
both objectives, archived results and fresh-process timings for all 17
cells of the Kepler-69 notebook. The [earlier Kepler-69 report](benchmarks/development211/REPORT.md) includes the
offline notebook, observed FITS inputs, uv profile, wheel and an independent
reader for the saved numerical results. It also covers the overlap regression
at a period one binary64 step above the shortest duration.
