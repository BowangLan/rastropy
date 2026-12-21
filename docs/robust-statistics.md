# Robust estimators and adaptive event histograms

Package-level exports in `rastropy.stats` provide independent Rust kernels for
`biweight_location`, `biweight_midvariance`, `biweight_scale` and event-mode
`bayesian_blocks`. The corresponding `rastropy.stats.biweight` names
reach the same local functions. Unsupported inputs use Astropy. The original classes remain available, including inside the optional
event search scope below.

## Batches

Use the three public functions with `axis=` on ordinary numeric arrays.
All three can also be used as callbacks to a grouped `rastropy.table.Table`
or `QTable` and on [packed light curves](table.md). For existing imports
use the original `astropy.stats` callbacks in one of these scopes.

* `with rastropy.accelerate_tables(aggregate=True):` covers table groups.
  Add `columns=True` for a single column's `groups.aggregate`.
* `with rastropy.accelerate_biweight():` covers axis calls via the top-level
  `astropy.stats` module and the two estimator bindings in an already
  imported `photutils.background.core`. Use this in a synchronous main-thread
  region. It temporarily changes process-visible bindings and restores the
  ones it still owns on exit. The fast path checks the thread and context.
  Aliases bound before entry can bypass the hooks. An alias captured inside
  the scope delegates after exit. Photutils' own fused Background2D kernel
  remains available and can avoid Astropy callbacks entirely.

The new batch path needs Astropy 7.2.4, NumPy 2.5.5 with its default
buffer size and error policy, supported Linux x86-64 floating-point controls
and unmodified reducers. Variance and scale defer on AVX-512 hosts.
Inputs are float32 or float64, or signed or unsigned integers up to 32 bits,
without dtype metadata. Values are widened to float64 as in Astropy.
The limit is 32 million inputs, four million groups and 4,096 observations
per group. Nonzero magnitudes must lie between 1e-30 and 1e30. Very small
positive MADs, extreme ratios, unstable denominators and nonfinite results
defer the entire column or array.

Table callbacks must be the unchanged default functions. Groups must be
nonempty, with at least 128 groups and a plain one-dimensional Column.
The [existing metadata and partition checks](grouped-statistics.md)
still apply. Masks, NaNs, custom callbacks and unsupported columns use the
reference. Qualifying adjacent columns can still accelerate.

Dense arrays must be C-contiguous with 2–4 dimensions, at least 256 elements
and at least two output groups. Supply an integer axis or an ordered tuple
of trailing axes. Use `M=None`, c of 6 for location or 9 for dispersion,
and ordinary Boolean options. The array path accepts quiet NaNs when
`ignore_nan=True` and the stock NumPy missing-data functions are in use.
An all-NaN group delegates the call to preserve warning order and behavior.
Use `rastropy.use_backend("astropy")` to disable acceleration.

See the [batch parity analysis](benchmarks/development256/PROOF.md)
for the assumptions about summation, power evaluation and observable state.

## Global biweight contract

The native domain is an exact plain NumPy float64 array of either byte order,
C-contiguous, finite, at least 256 values, maximum absolute magnitude <=1e50.
Calls reduce globally (`axis=None`), use a builtin Boolean `ignore_nan`, ordinary
finite scalar tuning constant `0.1 <= c <= 100`, and a builtin Boolean
`modify_sample_size`. `M=None` uses the sample median. Midvariance/scale also
accept finite scalar initial estimates bounded by 1e50; location accelerates
`M=None` or a NumPy float64 scalar. All custom NumPy error policies, axes, masks,
nonfinite inputs, other dtypes, custom scalar arithmetic and unsupported argument
forms use the reference.

Inputs are converted to aligned native-endian storage without mutating caller
bytes, then copied into Rust before releasing the GIL. Median and MAD use
separate selection storage. MAD is always centered on the sample median,
including when the user supplies a different initial estimate `M`. Contributions
retain original ordering, including zeros for excluded points, before pairwise
sums. Sample-size modification counts only strict `abs(u)<1` inliers.

Zero MAD returns the initial location for location, and zero for midvariance /
scale, matching the reference's scalar branch. An initial Python float is
**deliberately delegated** for `biweight_location`: Astropy 7.2.4 currently raises
`AttributeError` because that path calls `M.squeeze`. The wrapper preserves this
observable failure rather than repairing it. Array initial estimates, including
0D arrays, are also delegated so broadcasting, shapes and failure behavior stay
with Astropy.

Runtime guards delegate nonzero MAD <1e-50, `abs(u)>1e20`, values within
`128*epsilon*max(1,abs(u))` of the rejection threshold, near-cancelled weight
sums, and nonfinite results. Although rejected contributions are zero, Astropy
first computes their powers; the ratio guard prevents Rust from silently hiding
reference overflow warnings. Global numeric output parity is tested at
`rtol=2e-12, atol=2e-12`. Degenerate warnings/errors, dtype/shape, scalar type,
byte order effects and input/copy state are compared against Astropy.

The biweight formulas and strict rejection inequalities are unchanged in exact
arithmetic. Floating reduction and power arithmetic can round differently, so
this is empirical tolerance parity, not a global machine-code equivalence proof.
A formal condition-number/error bound for every permitted dataset remains open.

## Bayesian Blocks contract

Use the local function or a synchronous main-thread scope for existing
imports, including those inside histogram and plotting code.

```python
import numpy as np
from astropy.stats import bayesian_blocks, histogram
from rastropy import accelerate_bayesian_blocks, capture_dispatch

rng = np.random.default_rng(42)
seconds = np.cumsum(rng.exponential(np.repeat([0.8, 0.1, 0.9], 2000)))
with capture_dispatch() as calls, accelerate_bayesian_blocks():
    edges = bayesian_blocks(seconds, p0=0.01)
    counts, limits = histogram(seconds, bins="blocks")
print(edges, counts.sum(), calls)
```

The scope temporarily wraps the inherited `Events.fit` and `PointMeasures.fit`
methods and restores its bindings even on an exception. The change is visible to reflection.
Existing aliases of the public function use the same class. Previously bound
methods may bypass the scope. Do not change the class hierarchy or registry
while running. Other threads and unrelated contexts delegate. The main
validated profile uses Astropy 7.2.4, NumPy 2.4.6 or 2.5.5, Linux x86-64
and standard floating-point controls. The [ARM64 checks](benchmarks/arm_timeseries/README.md)
also exercise event and measurement paths on native Linux and macOS
with default floating-point controls. The ARM64 results cover these
time-series kernels only.

Use [`capture_dispatch(details=True)`](scripts.md#why-did-astropy-handle-this-call)
outside the scope to identify inactive hooks and explain individual
fallbacks. The direct Rastropy import supports the same capture.

The public signature is unchanged. Native acceleration supports `fitness='events'`
with a plain 1D numeric ndarray containing 32–2,000,000 finite original times,
bounded by magnitude 1e100, and at least 32 unique representable float64 times.
Times may be unsorted, repeated, byte-swapped, noncontiguous or readonly. With
`x=None`, repeated times become event counts. Explicit `x` must be a writable
plain numeric ndarray of matching shape with nonnegative integer counts and
sum <=2**48. `sigma` must be None. See below for `fitness="measures"`.
Regular events, lists, masked arrays and unsupported inputs are delegated.

Ordinary finite scalar prior keywords are supported with Astropy's precedence:
`ncp_prior` first, otherwise `gamma`, otherwise `p0`. Direct `ncp_prior` is in
(0,1000]. Gamma and p0 are in [1e-25,1], with a computed prior in (0,1000].
The actual prior is computed by the reference helper, so its empirical p0
formula and scalar arithmetic are preserved. Ignored lower-priority arguments
retain the reference's behavior; unknown keywords go through the reference.

Astropy's `Events.validate_input` performs sorting, duplicate counting, count
validation and specified failures exactly once before native entry. Its
in-place zero addition can change the sign of negative zeros in caller-owned
`x`, and readonly/native-dtype arrays can raise: these state transitions are
explicitly compared in tests. A native ambiguity fallback fits already validated
copies, avoiding repeated writes to the caller's original `x`.

Python creates Astropy's cell edges and block lengths. Rust uses functional
pruning of the Poisson rate objective, with conservative inner and outer
intervals. It always considers exact original boundaries. Integer prefix sums
are exact under the stated count limit. Rounded durations below 1e-100,
spans over 1e100, uncertain recovered predecessors and full splits
delegate. The worst case still has quadratic work and linear storage.

The [reasoning and tests](benchmarks/development261/PROOF.md) distinguish
the exact-arithmetic argument from the numerical assumptions. Agreement
of selected boundaries is tested byte for byte. Universal floating-point
equivalence is unresolved. To force the original computation, use
`RASTROPY_DISABLE_ACCELERATION=1` or `use_backend("astropy")`.

### Flux measurements with uncertainties

```python
from astropy.stats import bayesian_blocks
import rastropy

with rastropy.accelerate_bayesian_blocks():
    edges = bayesian_blocks(time, flux, error, fitness="measures")
```

The local `rastropy.stats.bayesian_blocks` supports the same string. In
the scope, instances and class arguments that use the exact Astropy
`PointMeasures` model can also reach Rust. The scope preserves the
original function identity. The [Kepler example](../examples/kepler_blocks.py)
uses ordinary Astropy imports.

Use 2–2,000,000 unique finite times up to magnitude 1e100 and a matching
writable array of finite measurements up to magnitude 1e12. Supply
standard errors between 1e-12 and 1e12 as a scalar, a one-element
array or one per measurement. Omitting errors implies unit weights.
These paths accept plain real numeric arrays with elements up to eight
bytes, nonoverlapping elements of x and independent error storage.
Time and measurement arrays must be one-dimensional. The prior rules
above also apply here, allowing a computed zero prior for gamma = 1.
Keep observations in chronological order. Astropy 7.2.4 leaves
per-sample errors in the supplied order when it sorts measurements.

For 2–256 time-ordered visits, use contiguous float64 vectors for
time, measurement and uncertainty. With disjoint measurement storage
Rust can prepare the weights, solve the partition and return the
edges directly. Other accepted layouts use Astropy's input preparation
before the Rust solver. The event fitness still requires at least 32
distinct times. See [short series, tie behavior and validation](benchmarks/variability/PROOF.md).

The [two-million-curve comparison](benchmarks/sparse_dispatch/README.md)
measures fitting, detection and false alarms with 8–22 visits. Earlier
and current dispatchers use the same Rust binary. Both reproduce the
[original simulation](benchmarks/variability/README.md). The
[stellar comparison](benchmarks/populations/README.md) includes
the cost of reading and preparing actual photometry and photon arrivals.

On a long quiet curve, [the original reverse scan](benchmarks/development293/PROOF.md)
can keep every candidate interval. For 1,024 or more samples,
Rastropy can try a second strategy if the reverse scan still has
384 possible starts in the first half of the curve. It bounds the
means that could make each start optimal. The forward sums can round
differently from Astropy. If a choice on the final path is uncertain,
the solver resumes the reverse scan. Both strategies run in Rust.

The [rounding argument and tests](benchmarks/gaussian_pruning/PROOF.md)
describe the assumptions, the tie rule and the remaining limitations.
Worst-case time is still quadratic. The
[paired measurements](benchmarks/gaussian_pruning/README.md) compare
both Rust solvers and Astropy on quiet curves, a single dip, frequent
changes and actual Kepler observations. A separate Python replay
includes the cost in candidate scores of starting both passes.
