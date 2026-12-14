# Robust estimators and adaptive event histograms

Package-level exports in `rastropy.stats` provide independent Rust kernels for
`biweight_location`, `biweight_midvariance`, `biweight_scale` and event-mode
`bayesian_blocks`. The corresponding `rastropy.stats.biweight` names
reach the same local functions. Unsupported inputs use Astropy. Its
`Events` and `FitnessFunc` classes keep their original implementations.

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

The public signature is unchanged. Native acceleration supports `fitness='events'`
with a plain 1D numeric ndarray containing 32–20,000 finite original times,
bounded by magnitude 1e100, and at least 32 unique representable float64 times.
Times may be unsorted, repeated, byte-swapped, noncontiguous or readonly. With
`x=None`, repeated times become event counts. Explicit `x` must be a writable
plain numeric ndarray of matching shape with nonnegative integer counts and
sum <=2**48. `sigma` must be None. Other fitness strings, fitness classes and
instances, lists, masked arrays and unsupported inputs are delegated.

Ordinary finite scalar prior keywords are supported with Astropy's precedence:
`ncp_prior` first, otherwise `gamma`, otherwise `p0`. Direct `ncp_prior` is in
[0,1000]; gamma/p0 are in (0,1], and the resulting prior must remain in [0,1000].
The actual prior is computed by the reference helper, so its empirical p0
formula and scalar arithmetic are preserved. Ignored lower-priority arguments
retain the reference's behavior; unknown keywords go through the reference.

Astropy's `Events.validate_input` performs sorting, duplicate counting, count
validation and specified failures exactly once before native entry. Its
in-place zero addition can change the sign of negative zeros in caller-owned
`x`, and readonly/native-dtype arrays can raise: these state transitions are
explicitly compared in tests. A native ambiguity fallback fits already validated
copies, avoiding repeated writes to the caller's original `x`.

Python creates the same cell edges and block lengths as Astropy. Rust evaluates
all candidate final blocks and retains predecessor states. Integer suffix sums
are exactly representable under the count bound. Candidate durations must be
>=1e-100; zero/rounded durations and excessive spans delegate so reference
warnings propagate. The implementation retains O(N²) time and O(N) state;
20,000 is a deliberate resource/domain limit, not evidence that adaptive
segmentation can process arbitrary million-event inputs efficiently.

NumPy and Rust/libm logarithms can round differently. At each recurrence the
best and runner-up candidates must be separated by more than
`256*epsilon*(R+1)*max(1, abs(prior), abs(candidate score), abs(fitness))`.
Ties and near-ties rerun the reference. The full split case is also delegated
because the reference's finite backtracking buffer has special observable
boundary behavior. Native results select the exact original edge entries;
**edge membership is compared exactly**, rather than accepting approximately
similar partition locations.

The DP recurrence describes the same exact-arithmetic optimization problem.
The ambiguity screen is conservative engineering, **not a verified error bound
for every DP state**. Universal partition equivalence under floating-point
logarithms and accumulated best scores remains unresolved. Randomized,
parameter-precedence, duplicate, count-state, prior-tie, boundary and failure
tests provide empirical validation; no analytical proof or universal speedup is
claimed. Runtime `RASTROPY_DISABLE_ACCELERATION=1` and `use_backend('astropy')`
retain the reference for rollback and comparison.
