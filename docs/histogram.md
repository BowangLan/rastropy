# Histogram compatibility and accelerated domains

Package-level `rastropy.stats.histogram` and `calculate_bin_edges` preserve
Astropy's public signatures. Their implementation lives in `_histogram.py`.
The canonical `rastropy.stats.histogram` module is now a local shim exposing
those same functions; other names forward to the original Astropy module.
Preloading/rebinding retains the accelerated package-level callable despite the
module/name collision. The shim has its own module identity and does not forward
attribute assignments into Astropy or change an original function's globals.
No global callback or NumPy/Astropy function is monkeypatched.

## Numeric uniform bins

For ordinary builtin integer `bins` in [1,4096], a plain finite NumPy float64
array of at least 16384 values, no weights and no density normalization, Rust
counts values against the exact edges constructed by Astropy/NumPy. Float64 of
either byte order, multidimensional arrays, noncontiguous/unaligned inputs and
readonly storage are supported. Normalization copies to aligned native-endian
C storage when required; the Rust entry point then owns snapshots before
releasing the GIL. All conversion, allocation and edge construction remains
inside the public call and its benchmark timing.

For at least 1,048,576 values, the implementation counts disjoint chunks of
65,536 values against the same reference-created edge array. Native-endian,
aligned snapshots stay bounded to a chunk; endian/alignment conversion also
happens per chunk. Flattening noncontiguous or Fortran-order inputs into logical
C order can still require a whole-array copy. Smaller arrays retain a single
native call. Every chunk's integer `intp` counts are accumulated exactly: each
partial count and each accumulated count is at most the total input length, so
addition cannot overflow within NumPy's address-space constraints. Chunk seams
change neither edge comparisons nor inclusion of the final edge.

If any chunk returns the native fallback signal, all accumulated counts are
discarded. NumPy counts the full original input exactly once using the already
computed edges; edge calculation and callbacks are not repeated. Tests cover
late NaN/Inf/signaling-NaN values, a forced fallback after valid chunks, exact
threshold/multiple sizes, one-value tails and edge-adjacent samples at chunk
boundaries. Inputs and their byte order/writeability stay unchanged. This is a
cache/memory refinement for eager in-memory histograms, not out-of-core input or
a streaming-only substitute for a materialized reference result.

The range is None or an ordinary finite ascending numeric tuple/list of length
two with endpoints bounded by 1e100. Edge magnitudes are bounded by 1e100. Finite outside-range values are excluded
before index arithmetic; their original magnitudes need not be bounded.
Finiteness is checked during counting, avoiding extra full-data validation passes.
A nonfinite value discards the partial native result and selects NumPy counting
with the already computed edges; auto-range errors still come from the reference
edge constructor before counting. Tiny spans below 1e-100, repeated edges and unsupported options use NumPy after
reference edge construction. Equal/reversed/nonfinite ranges, small arrays,
other input dtypes, explicit edge sequences, array subclasses/quantities/masks,
weights and density requests use the full reference path, preserving its
warnings, specified failures, return types, array protocols and argument order.

Bin indices begin with a uniform-grid estimate but are corrected by comparisons
with the actual supplied edges. The floating estimate is only a search hint;
it does not determine final membership. Strictly increasing edges and finite
values ensure the correction loops terminate at the unique interval:
`edge[k] <= x < edge[k+1]`, with the last edge included in the last bin. There is
no epsilon band that can move a value across an edge. Exact boundary values,
both adjacent representable floats, outside-range samples and signed zero are
reference-oracle tests.

Each included sample increments exactly one integer counter. Output counts use
NumPy's `intp` dtype, cannot be negative, and sum to the number of included
samples. Under the supported input-size/address-space constraints a counter
cannot overflow `isize`, since no counter exceeds the input length. These are
algorithmic invariants under ordinary IEEE comparisons, rather than a
machine-checked proof of the compiler or PyO3/NumPy bindings. Differential tests
require **exact counts and byte-identical edges**, not a floating tolerance.

`calculate_bin_edges` itself keeps reference construction for numeric bins.
Its explicit-edge input is returned unmodified, including object identity,
regardless of a range argument, just as Astropy does.

## Bayesian block composition

For builtin `bins='blocks'`, plain finite numeric ndarrays containing 32–2,000,000
values, weights=None and an ordinary range, the wrapper performs Astropy's same
flattening and inclusive range filtering, then calls the existing guarded
`rastropy.stats.bayesian_blocks`. Its native-domain, tie handling, count rules,
prior arithmetic and unresolved DP error obligations are documented in
[robust statistics](robust-statistics.md). Filtered small, degenerate and ambiguous
cases retain that function's reference fallback. After block selection, requested
range endpoints replace the first/last edges exactly as Astropy does. Histogram
counting of the resulting adaptive edges uses NumPy.

This composition closes the internal-callback gap in which Astropy's histogram
function called its own reference Bayesian Blocks despite importing the public
function through rastropy. The DP's own dispatch audit records the actual
native/reference route; a native win is never inferred solely from the requested
bin method. The algorithm remains quadratic in the number of unique events.
Large aggregate datasets should be benchmarked as their actual independent event
series, rather than claiming that a single million-event DP is efficient.

## Other rules, callbacks and proof gaps

Scott, Freedman–Diaconis and Knuth widths/edges remain reference implementations.
Knuth's optimizer and repeated objective evaluations are not reimplemented.
Weighted estimates for named rules retain Astropy's `NotImplementedError` and
its preceding range-filter behavior. Density normalization and unsupported NumPy
keywords retain reference arithmetic and failures.

Source-module bin-edge/Bayesian callbacks and NumPy histogram/edge functions are
checked before enabling accelerated routes. Replaced callbacks select the
reference pipeline, preserving call counts and results. Custom array protocols
are also delegated before conversion. Tests compare warnings/errors, exact
values, dtype/shape, edge-object identity and input byte-level immutability.
They exercise numeric/named rules, ranges, weights/density, NaNs, masks,
quantities, array layouts, callbacks and canonical deep-import shims.

Integer counting membership has a direct interval argument, while universal
Bayesian partition equivalence remains empirical and guarded. No exhaustive
proof covers arbitrary callbacks or library versions; parity is validated
against the pinned Astropy/NumPy versions. No weighted-workflow fraction or
universal speedup follows from this expanded API surface.

## Measurement evidence and reporting status

The original super-tier uniform-histogram experiment remains in
[the retained super.json report](benchmarks/reductions/super.json). Its main
Astropy comparison was inconclusive, and its recorded NumPy integer-bin control
was faster than the candidate. That regression, its raw samples and its source
identity remain part of the evidence.

The current chunk refinement is a separate source revision. Its
[histogram_super remeasurement](benchmarks/reductions/histogram_super.json)
measured 1.59× against Astropy and 1.34× against NumPy's integer-bin algorithm at
ten million values. Medium/large runs measured 1.43×/1.59× against Astropy and
1.34×/1.33× against NumPy. All three main comparisons passed the A/A noise
screen with seven rounds; the named-control intervals remain descriptive.
The [results summary](benchmarks/reductions/results.md) distinguishes the
original run from the refinement and links both source identities and samples.

The current histogram suite has 143 passing tests, including chunk boundaries,
exact counts/edges and late-fallback state/warning behavior. These tests provide
empirical parity evidence, separately from the completed timing experiments.
No 100× histogram speedup or population-wide workflow coverage is claimed.

The post-0.12.1 working tree corrects public count ownership with one final
NumPy copy on accepted native calls. Counts and edges retain their values;
counts now own ordinary NumPy storage and support the same resize operations
as the reference. Edges and reference fallbacks are unchanged. The
[28 ownership regressions](../tests/test_histogram_ownership.py) cover direct
and chunked inputs, sharing, mutation and fallback observations.

A separate private AVX2/four-shard prototype passed its native and differential
checks, but all three new medium/large/super timing stability screens failed.
It remains private, with no qualified gain or default promotion. Historical
timings above keep their earlier sources and weaker A/A policy; they are not
measurements of the new public ownership copy.
