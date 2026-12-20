# Statistics contract

## Bootstrap resampling

`rastropy.stats.bootstrap` accelerates a one-dimensional sample with
replacement. To keep Astropy imports, look up `astropy.stats.bootstrap`
inside `with rastropy.accelerate_bootstrap():` or use `--scope bootstrap`
in the [script launcher](scripts.md). A previously imported function
remains bound to its original implementation.

NumPy supplies the original sequence of random indices. Rust gathers raw
samples, finds medians from rank counts or evaluates sums, means, variances
and standard deviations in draw order. Pass the corresponding NumPy function
directly as `bootfunc`. For a custom statistic Astropy still performs the
initial shape probe and invokes the callback for every resample.

Use a plain array with finite float64 or small integer values and at
least 32 replicates. Raw sampling also accepts finite float32 and wider
integer values. The resample width can be at most 65,536. Use the
locked Linux x86-64 profile with the default NumPy MT19937 stream.
Do not share the generator with concurrent callers. A batch holds up
to 524,288 indices. The returned array still needs its full allocation.

See the [exact input bounds and parity evidence](benchmarks/development319/PROOF.md),
[Astropy and Rastropy timings](benchmarks/development319/README.md)
and [SDSS example](../examples/sdss_bootstrap.py).

## Delete-one jackknife

`rastropy.stats.jackknife_stats` supports the six NumPy statistics
`mean`, `average`, `sum`, `median`, `std` and `var`. Pass the function
itself. A lambda, a partial function or a custom statistic uses Astropy.

```python
import numpy as np
from rastropy import capture_dispatch
from rastropy.stats import jackknife_stats

residuals = np.random.default_rng(7).normal(size=2048)
with capture_dispatch() as calls:
    estimate, bias, error, interval = jackknife_stats(residuals, np.mean)
print(estimate, error, interval, calls)
```

To keep existing imports, use `--scope jackknife` in the
[script launcher](scripts.md) or look up `astropy.stats.jackknife_stats`
inside `with rastropy.accelerate_jackknife():`. An existing local
reference to the Astropy function keeps the original behavior.

Use the locked Linux x86-64 profile with Astropy 7.2.4 and NumPy 2.5.5,
a plain one-dimensional ndarray of finite float32, float64 or integer
measurements and the default floating-point settings. The maximum length
is 16,777,216 for the first four statistics and 65,536 for `std` or `var`.
The [numerical contract](benchmarks/development309/PROOF.md) lists
magnitude limits and other conditions. All six accelerated paths need
linear space. Variance and standard deviation retain quadratic work.

For at least 512 measurements, [Rust can compute four or eight variances
at a time](benchmarks/development359/PROOF.md) on supported CPUs. Each
omission keeps its own mean and the original order of additions.
The [SDSS experiment](benchmarks/development359/METHOD.md) checks
every variance against NumPy and the exported estimates against Astropy.

**Check eligibility before processing large inputs.** Unsupported calls
fall back to Astropy and may allocate an n by n − 1 float64 matrix.
For example, 50,000 measurements would require about 18.6 GiB for the
matrix alone. Requesting `jackknife_resampling` directly always returns
the original dense resamples. The [SDSS study](benchmarks/development309/README.md)
shows how to check dispatch on a bounded sample.

## Clipping and robust summaries

`rastropy.stats` preserves Astropy exports. `SigmaClip`, `SigmaClippedStats` and
unimplemented functions remain reference objects. An explicit
[original class scope](sigma-clip.md) can accelerate global clipping and
[exposure stacks](sigma-clip.md#exposure-stacks) inside those classes.
Stack clipping is also available directly in `sigma_clip`. The
[exposure reduction guide](exposure-reductions.md) covers
`sigma_clipped_stats(..., axis=0)`, five scoped summary methods and
the optional CCDProc interface.
The following four functions also use Rust directly. The table gives the
float64 paths. Additional clipping inputs are listed below it.

| Function | Accelerated input domain | Output contract |
| --- | --- | --- |
| `median_absolute_deviation` | Global `axis=None`: the narrow domain described below. Integer axis: exact `numpy.ndarray`, float64 of either byte order, C-contiguous, at least 256 values, all finite with absolute values <1e100, at least 64 elements along that axis; `func=None`, boolean `ignore_nan` | Scalar or float64 array with the same reduced shape and reference dtype descriptor/metadata and ownership; exact numerical equality in differential tests, no input mutation. `ignore_nan=True` array representation requires audited NumPy 2.5.5/Astropy 7.2.4 sources; other versions use Astropy. |
| `mad_std` | Same domain | MAD multiplied by Astropy's factor 1.482602218505602. |
| `sigma_clip` | Exact C-contiguous float64 ndarray of either byte order, at least 256 finite values with absolute values <1e100, NumPy underflow policy `'ignore'`; global `axis=None`; `cenfunc='median'` (default) or `'mean'`; `stdfunc='std'` or `'mad_std'`; `grow=False`; positive finite builtin float/int or NumPy float32/64 thresholds; builtin boolean output controls; maxiters positive builtin int <=1000 or None | Exact selected values, masks, dtype, shape and copy/alias semantics in tested cases; float64 bounds within rtol=2e-12/atol=2e-12. |
| `sigma_clipped_stats` | Same global clipping domain; no `mask` or `mask_value`; builtin integer `std_ddof` in [0,1000], smaller than the accepted sample count | Tuple of NumPy float64 mean, median and std; differential rtol=2e-12/atol=2e-12, exact median in tested cases. |

Both clipping functions also accept the [typed global domain](sigma-clip.md)
for exact float32 ndarrays, ordinary float32 MaskedArrays and ordinary
float32 or float64 Quantities, including strided data. No scope is needed.
The adapter checks the original Astropy class and runs the global iteration
without installing a class hook. An active class scope can still handle
calls through Astropy. Explicit mask and mask value arguments to
`sigma_clipped_stats` delegate. For the additional domain Astropy's
nan-aware reducers produce the mean, median and standard deviation of the
compacted population, preserving units and scalar dtypes. The same
`std_ddof` conditions apply. The [differential tests](../tests/test_quantity_clip.py)
check data and bound bytes, unit identity, mutations and warnings.

Version 0.9 also accelerates a separate short-stack domain for MAD and
`mad_std`: plain canonical native float64 arrays of shape `(3,H,W)` or
`(6,H,W)`, `0 < H*W <= 4194304`, aligned C-contiguous storage, `axis=0` or
`axis=(0,)`, `func=None` and `ignore_nan=False`. Inputs may be readonly. This
path requires audited NumPy 2.5.5 / Astropy 7.2.4, the default NumPy error
policy and no error callback. Rust checks finite absolute values <=1e9 and
rejects input negative zero. Its hardware guard admits Linux x86_64 nearest
rounding, gradual underflow and masked floating-point exceptions. Other
versions, platforms, policies and numeric values retain the reference. The
global correction and large-axis domain remain separate.

The working-tree global MAD correction admits exact one- to four-dimensional, native-endian,
aligned C-contiguous float64 arrays with no dtype metadata, at least 256 elements,
`axis=None`, `func=None` and `ignore_nan=False`. Values must be zero or have absolute
value in `[2**-128, 2**128]`. It requires the audited CPython 3.12.16, NumPy 2.5.5,
Astropy 7.2.4 and native binary, verified source/function identities, default NumPy
error settings and buffer size, and default Linux x86_64 floating-point controls.
The two- to four-dimensional route prepares a canonical C-order flat view during
non-mathematical admission, restores the incoming FP environment, and then uses
the unchanged Rust/status operation sequence. The original 1D route retains its
literal input object. Other global calls delegate to Astropy, including higher-rank, nonnative,
strided, unaligned and metadata-bearing arrays. Rebuilt binaries whose identity
has not been audited also delegate this path.

A custom NumPy underflow policy selects Astropy, preserving warnings/errors from
underflowing intermediate arithmetic. Unsupported forms call Astropy, including
custom reducers, mask growth, clipping over axes, other tuple axes for MAD, NaN/Inf
warnings that reach the caller and invalid argument failures.
`mask_value` retains Astropy's approximate value masking. Backend contexts and
`RASTROPY_DISABLE_ACCELERATION=1` select the reference without monkeypatching it.

The existing global/large-axis and clipping paths accept FITS data's common
big-endian float64. Before their native entry, `np.require` makes
an aligned, C-contiguous native-endian representation when necessary; it never
byteswaps caller storage in place. Rust then copies that representation into its
owned snapshot before releasing the GIL. Conversion and its extra allocation are
part of the public call and benchmark timing. Native-endian aligned inputs need
no extra normalization copy. Unaligned valid NumPy inputs are normalized through
the same route. Clipping builds masked or flattened accepted outputs from the
**original** array, preserving its byte order and `copy`/alias behavior. Scalar
MAD and ordinary float64 array clipping summaries use NumPy float64
scalars, as Astropy does. Native-endian axis MAD arrays preserve
the input dtype descriptor object, including metadata and metadata-free cloned
descriptors. A nonnative-endian reduction creates a fresh native-byteorder
descriptor retaining its metadata. The final reduced array is allocated directly
in its output shape and owns ordinary NumPy storage (`base is None`); it is not a
reshape view over the temporary flat native result. Readonly inputs still produce
writable independent results. `mad_std` keeps Astropy's unchanged multiplication,
which produces an owned array and preserves the selected descriptor.

Finite `ignore_nan=True` axis reductions have a different reference allocation
contract. On audited NumPy 2.5.5/Astropy 7.2.4 sources, MAD returns a view of a
same-shaped, C-contiguous ordinary NumPy owner. Reduction lengths below 600 keep
the descriptor rule above; lengths at least 600 select a canonical float64
descriptor with no input metadata, following NumPy's scalar `apply_along_axis`
path. The implementation preserves both returned-view and base-array state.
The source/version guard checks six layout-path source files once at import and
checks the live public reducer aliases; unreadable/changed sources, other
unverified versions and a non-NumPy Astropy NaN reducer select the reference for
these array results. Scalar/global behavior stays unchanged. This guard assumes
canonical imports and stable transitive source/globals; it is not an arbitrary
monkeypatch or cached-bytecode security proof.

The array-axis MAD kernel reads strided values from an owned flat snapshot using
`outer × reduction_length × inner` dimensions. It reuses one selection buffer
per reduction and never transposes or mutates caller storage. Empty reduction
axes and invalid axes go through the reference. Reductions shorter than 64
retain the reference except for the separately bounded short-stack path above.

Rust clipping owns accepted values in their original order. Median selection
uses separate scratch storage: partitioning accepted values before calculating
variance would change summation order and potentially mask membership. The
standard deviation is always computed about the **mean**, including when the
clipping center is the median. Robust `mad_std` dispersion computes its own
median, even if clipping is centered on the mean. Global clipped summaries reuse
the clipping result in the same native call, then compute all three requested
statistics; `std_ddof` affects the final reported dispersion, not the clipping
thresholds.

`masked=True,copy=False` returns independent mask storage and data sharing the
caller array, as Astropy does. The mask and returned bounds derive from the
final iteration. `masked=False` uses accumulated accepted membership. If final
bound membership disagrees with accumulated selection, the operation falls back.
The caller array, its writeability and cosmology or other unrelated state are
never modified.

## Equivalence and proof obligations

This is **empirical validation**, not a formal proof of all floating-point
behavior. Randomized differential tests compare Astropy outputs, warnings,
exception types/messages, shape/dtype, masks, copy state and immutability. MAD
and summary medians use exact numerical comparisons where specified. The
existing generic Rust MAD path uses selection rather than NumPy's partition
implementation; the short-stack path uses insertion sorting. Finite values are
bounded so addition, subtraction and squared deviations do not overflow for
feasible array sizes. Signed-zero minutiae inside intermediate medians are not
a formal proof target; returned absolute deviations are nonnegative.

The [public MAD FP diagnostic](parity-audits/public-mad-fp167/REPORT.md)
records a concrete status difference on the accepted 0.13.0 binary, with
Astropy 7.2.4 and NumPy 2.5.5 on Linux/x86_64. For 257 contiguous float64
zeros, three reference calls left `FE_INEXACT` set; the first accelerated call
also set it, but its warm repeat left it clear. All five observed results were
identical positive-zero `numpy.float64` scalars and the input bytes were
unchanged. This is a bounded counterexample to hardware status equivalence,
not a numeric-output failure or a first-call mismatch. A proposed SIMD
data-quickselect/log2 explanation was excluded by the inspected
two-partition-index source path.

The [working-tree correction](parity-audits/main-mad176/REPORT.md) retains Rust's
MAD arithmetic and executes the
reference's tiny integer partition-index sorts and singleton NumPy mean
operations in the observed order. Admission uses integer bit tests and restores
the incoming environment before numerical work; it does not overwrite the
status produced by MAD arithmetic. The domain bounds establish that the
nonzero intermediate deviations and median results are normal and cannot
overflow or underflow. This is a bounded arithmetic argument, conditional on
the audited implementation and runtime assumptions. Matching final status,
return bits, warnings, failures, dispatch and input state is empirical validation:
346 new tests and 658 affected historical tests, with 62 subtests, passed on the
actual main package. The tests cover repeated calls, incoming status flags,
changed controls, replaced dependencies and rejected input forms. They do not
prove universal equivalence, full floating-point environment equivalence or
allocation-failure behavior. Large-axis and short-stack paths have no new
floating-point status proof from this correction.

A subsequent mixed statistics/imaging run exposed sensitivity to external GC
timing callbacks on a custom-reducer error path. Matched controls also observed
different status flags between Astropy calls; disabling automatic GC during the
observation window made the fixed reference/reference and reference/candidate
comparisons agree. The FP fixture now controls that policy and restores the
original GC-enabled state, retaining all assertions and test identities. The
mixed 1,887 tests and 62 subtests passed with this explicit observer policy.
The original failure remains recorded; the controls do not prove its exact
historical cause or natural-GC/finalizer equivalence. The bounded status argument
assumes no interleaved external floating-point callbacks during observation.

Clipping's unresolved obligation is threshold classification under different
reduction arithmetic. Rust follows NumPy's float64 pairwise summation tree and
ordinary IEEE operations, but cannot promise identical arithmetic on all NumPy
builds or CPUs. Each iteration checks proximity to either bound using
`128 * epsilon * max(abs(input)) * max(log2(N),1)`. Ambiguous cases rerun Astropy.
This is a conservative engineering guard, **not a verified floating-point error
bound**. Exact mask parity over every representable float remains unresolved;
the supported fast-domain claim is test-backed with this explicit limitation.
Constant arrays, threshold equality, unstable classification, and extreme
offsets with tiny scatter take the reference path. Returned bounds and summary
mean/std values have tolerance parity rather than guaranteed bitwise parity.

`maxiters=None` uses at most N+1 native iterations: every changing iteration
removes at least one element. Empty accepted sets and invalid final degrees of
freedom fall back, preserving reference warnings and NaN/masked outcomes.
Outside the [explicit class scope](sigma-clip.md), original object calls
remain Astropy's. The scoped loop has a separate 1,000-pass limit and
preserves final bounds and iteration state on the original objects.

Run `uv run pytest tests/test_stats.py tests/test_mad_output_state.py tests/test_short_stack_mad.py tests/test_mad_status174.py tests/test_mad_nd.py` for
differential, representation and Hypothesis cases;
`PYO3_PYTHON="$PWD/.venv/bin/python" cargo test` includes selection, summation,
threshold and quadrature unit tests. Test cases cover default median/std,
mean/std, robust MAD dispersion, skewed populations, convergence, masks, NaNs,
axis behavior, both byte orders, readonly/unaligned storage, original byte-level
immutability, threshold-adjacent floats, scalar promotion, and NumPy underflow
error policies. `tests/test_mad_output_state.py` separately checks output/base
classes, raw bytes, dtype metadata and identity relationships, ownership,
writeability, strides, nested metadata sharing, the 599/600 NaN-reducer boundary,
positive/negative axes and unverified-source fallback. A new API's Rust dispatch is asserted explicitly so a passing
reference fallback cannot masquerade as accelerator validation.

## Short-stack equivalence obligations

The short-stack kernel snapshots the input before releasing the GIL, sorts
three or six finite values per pixel, takes the same selected median value or
middle-pair addition/division, then repeats median selection on absolute
deviations. It uses neither approximations nor fast-math. The bounds prevent
overflow, and the hardware guard retains gradual underflow. The output is a
fresh ordinary NumPy allocation in the reduced shape; the unchanged Python
`mad_std` multiplication supplies the scale factor.

These source properties support a conditional arithmetic/ownership argument;
they are not a machine-checked proof over all binary64 inputs, compilers or
NumPy implementations. Focused differential tests check exact bytes against
the saved Astropy function and a separate NumPy expression, including random
IEEE values, subnormals, ties, permutations, signed-zero rejection, domain
boundaries, storage/descriptor state, readonly inputs, callback order and
specified failures. Newly built Python 3.12 and 3.13 candidate wheels exercise
native dispatch; the Python 3.11 candidate with NumPy 2.4.6 exercises public
fallback. Tests assert actual native attempts separately from accepted results.

Canonical installed reference code and stable transitive globals are
assumptions. Floating-point sticky flags, errno, allocation failure behavior,
auditing/tracing/reflection, weak references and arbitrary concurrent native
mutation are not proven equivalent. Backend and environment-disable controls
precede this path, and unsupported forms call Astropy. Direct public calls
install no Astropy function or method patch. An explicit
[`accelerate_sigma_clip()` scope](sigma-clip.md) is independent of this short-stack path.

The separately retained direct-call benchmark measures a private candidate
with its own source/wheel/native hashes and a retained 0.8.1 metadata tag.
Two natural observed CCD tiles pass A/A and establish 1.87× and 2.05× gains;
five smaller cases fail A/A and remain inconclusive. Those timings include all
public guards and scaling, exclude FITS/stack setup, and do not measure the
new 0.9 release binary, a full CCD pipeline or the 100×/90% target. The older
one-slot-scope timings measure another boundary and are not substituted for
direct-call results. Domain admission does not guarantee a gain on every input.

## Native audit and build attribution

`rastropy._native.build_info()` embeds Cargo's actual profile, optimization level,
target triple, debug assertions and crate version. All kernels currently use one
native thread, release the GIL during numeric work and disable fast-math. Record
this information with benchmark results; an editable build alone does not prove
that Cargo optimized the extension. Dispatch and size thresholds are engineering
choices, not a guarantee of a speed advantage on every CPU or dataset.

Extended precision, custom scalar subclasses and integers too large to represent
exactly in float64 retain Astropy's scalar promotion and failure behavior. The
private extension validates dimensions and data bounds before indexing. Arbitrary
user-supplied quadrature roots/weights do not acquire an accuracy guarantee.

Ownership audit: every `py.detach` computation reads owned Rust `Vec` snapshots,
not borrowed NumPy slices or Python objects. Kernels transfer owned allocation
storage through numpy/PyO3; the public axis MAD wrapper reconstructs the ordinary
NumPy-owned output/base representation described above. The short-stack module
has two narrowly scoped unsafe blocks: read-only hardware control queries and
a mutable slice of its fresh, unexposed NumPy output. Their safety conditions
are documented at the call sites. No raw pointer indexing or global mutable
numeric buffers are used. This source review plus tests is
not a formal proof of binding/runtime dependencies. Concurrent native mutation
of an array during snapshot creation has no atomic-snapshot guarantee: callers
must keep input buffers unchanged while calls execute.

## MAD representation correction

The released 0.8 axis MAD path exposed a reshape view over the flat Rust output,
and could lose float64 dtype metadata or a metadata-free cloned descriptor.
Numeric equality did not establish ownership/descriptor parity. The Python
reconstruction correction retains supported endian and metadata-bearing inputs;
no Rust arithmetic or short-stack prototype is promoted by it. The original
0.8 wheel/source and before/after witnesses are retained separately. Earlier axis-MAD
benchmarks measured the earlier reconstruction; their timing numbers do not
measure this correction or its additional NumPy allocation/copy.

## Clipping mask representation correction

The post-0.12.1 working tree constructs a masked clipping result using Astropy's
`masked_invalid(data, copy=copy)` followed by its mask-update pattern. The former
direct MaskedArray constructor produced a different raw mask owner for
`copy=True`, despite equal mask values. The correction preserves immediate
views, NumPy-owned base storage and sharing in both copy modes. Unmasked output,
native arithmetic, guards and reference fallbacks are unchanged.

The [69 mask-storage regressions](../tests/test_sigma_mask_storage_ownership.py)
compare data/mask values, flags, base chains, resize outcomes, input sharing,
internal mask state and actual reference input-mask mutations on fallback.
This remains empirical validation under the ordinary-runtime assumptions;
allocation-failure timing, concurrent mutation and every hidden state are not
proved equivalent. The extra finite-mask scan/allocation needs fresh performance
measurement; previous clipping timings keep their original reconstruction.
