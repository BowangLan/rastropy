# Compatibility evidence and outstanding obligations

## Scope and reference

The reproducible reference is Astropy 7.2.4 on CPython 3.12, pinned in `uv.lock`.
The package constraint is Astropy >=7.2,<8; tests of another dependency version
are required before asserting parity for that environment. This prototype uses
some Astropy internals, including cosmology integration/serialization hooks,
table column and metadata construction, Time format selection and WCS transform
hooks. A new Astropy release requires revalidation of those integration points.

The supported public import prefix is `rastropy`. Astropy's unimplemented
namespaces are aliased to the original modules, preserving class identity,
unit/format registries, object pickling and exceptions. `astropy` is never
shadowed, and ordinary imports install no method patches. The explicit
[`accelerate_tables()` context](accelerate-tables.md) temporarily replaces
selected original table method descriptors and restores its owned bindings on
exit. Namespace forwarding is behavioral reuse, not independent
implementation coverage. The version/configuration namespace belongs to
rastropy where explicitly defined; module `__name__` of forwarded objects remains
`astropy.*`. Requiring package provenance or exact repr/module strings to change
to `rastropy` is outside the contract. Arbitrary plugins that introspect package
layout, distribution metadata, private APIs or monkeypatch Astropy after import
are not verified. Some wrappers retain imported reference callables; others call
reference module attributes. Arbitrary runtime monkeypatch equivalence is outside
the supported contract.

## Canonical deep imports in 0.7

Ten local source shims now expose the same functions/classes as the corresponding
local package exports. Other attributes forward to original Astropy objects.

| Package | Local deep module paths |
| --- | --- |
| statistics | `rastropy.stats.sigma_clipping`, `rastropy.stats.funcs`, `rastropy.stats.biweight`, `rastropy.stats.histogram` |
| time / coordinates | `rastropy.time.core`, `rastropy.coordinates.sky_coordinate` |
| tables | `rastropy.table.table`, `rastropy.table.operations` |
| WCS / convolution | `rastropy.wcs.wcs`, `rastropy.convolution.convolve` |

Local source files take precedence over alias caching. Histogram/convolution
preloading retains the package-level callable despite the module/name collision;
parent reloads refresh bindings. The
[import/reload tests](../tests/test_routes_reload.py) and
[class-path tests](../tests/test_time_coord_deep.py) check independent import
orders, reference metadata/registries and serialization behavior. No second
Astropy source namespace is executed, and original Astropy classes/registries
are not replaced. The [retained prototype](prototypes/deep-imports/README.md)
records earlier source and bounded review evidence, not the current wheel.

These shims are distinct modules with their own file/spec identities.
`table.table` and `convolution.convolve` add explicit `__all__` where the original
module lacks it. Local class, format-registry-view and restoration gaps remain.
Rebinding an attribute on a forwarding shim does not change an original
function's globals. Caller-only import rewriting still does not redirect
Astropy imports bound inside unchanged downstream dependencies.

## Original table classes in 0.8

The explicit table context can reach guarded grouping and selected aggregate
calls on existing original `Table` and `QTable` instances, including calls inside
dependencies that retain those classes. It preserves original table and group
classes. Grouping is enabled by default; reductions require `aggregate=True`.
Saved method aliases bypass the scope. Background threads and unrelated
execution contexts retain reference dispatch; activation is main-thread-owned.

The [scope contract](accelerate-tables.md) declares admission, restoration and
concurrency assumptions. The grouping, aggregation and public admission suites
exercise outputs, storage, input/cache state, callbacks, warnings/failures,
context ownership and restoration. The [0.8 release](releases/0.8.0/README.md)
binds the complete installed-wheel results to its actual payload. Targeted
[Python 3.11/3.13 checks](compatibility/table-scope08/README.md) retain separate
source overlays and older native binaries; they are not new 0.8 wheel builds.
Method identity, stack inspection, warning source locations and traceback
provenance can differ. These empirical checks establish neither full observer
equivalence nor downstream workflow speed or population coverage.

## Experimental default-mean preparation

The current explicit `accelerate_binning_pipeline(mean=True)` adds Rust sum/count
preparation for the original specialized default mean, with its genuine NumPy
finishing operations. Its [contract](default-mean.md) separates conditional
reduction-tree reasoning, tested domains, literal fallback behavior and open
obligations. The [integer preflight](default-mean.md#declining-a-late-invalid-value)
now restores the saved state on a late decline. The strict Python 3.11
failure remains recorded and full state equivalence remains open.
The development203 core cohort retains 650 passing cases and one
strict complete-FENV-image failure. No fields or assertions are removed to make
that gate pass. Fixed no-op controls reproduce metadata variability outside the
reducer, without identifying the cause or proving neutrality. The selected
profile's301 passing cases do not erase that failure. All subsequent203 workflow
and timing results are diagnostic, with full-state/release/coverage qualification
false and zero new project votes.

## Surface matrix

| Workflow surface | Implementation | Evidence |
| --- | --- | --- |
| units/constants, spectral equivalencies | Astropy module identity | Unit registry propagation, conversion failures, spectral workflow benchmark |
| coordinates/catalog transforms | Rust fused plain-direction ICRS/Galactic transforms and bounded pair operations; other paths Astropy | Frame/units/shape, custom graph, output-pole and meridian-cut boundaries, mixin roundtrip |
| Time/TimeDelta | Time subclass with ERFA calendar conversion, Rust string assembly and direct integer datetime64 counts; TimeDelta reference | Exact strings/count bits/units, leap seconds, ns wrap/NaT, rounding, subformats, cache/state, registry and serialization tests |
| Table/QTable | Local Astropy container subclasses, plus an explicit scope for original classes; Rust stable grouping/unique for 1–8 boolean/signed/unsigned keys, shared/named-key joins with unique or version-gated linear duplicate matches, and guarded per-column grouped float64/float32 reductions | Full-width extrema, lexicographic priority, run compression, exact duplicate row order, callback/cache transitions, grouped reduction contracts, scope ownership/restoration, masks/units/metadata, failures and serialization tests |
| FITS/ASCII | Astropy module identity | FITS checksum/write/update/read/memmap and failure tests; ECSV roundtrip |
| [CCD file reads and preparation](benchmarks/development251/PROOF.md) | Scoped FITS decoding into private allocations. Separate helper for row overscan and response masking. | Header bytes, truncation, lazy sections, aliasing, masks, normalized cuts, exception and warning comparisons |
| WCS | WCSLIB parsing/state with bounded Rust two-axis RA/DEC TAN transforms | Numerical inverses, header mutation, longitude/conditioning boundaries, origin-induced input mutation and distortion fallback |
| timeseries | Original classes/binning; guarded Rust gap/index work and admitted grouped reductions; explicit scope can reach prebound original aggregate aliases inside unchanged Lightkurve | [Downsampling contract](downsampling.md), [original-import Lightkurve checks](lightkurve-benchmarks.md), full selected Kepler/100k A/A/R; candidate-only 1m is not reference parity; full hidden-state equivalence unproved |
| modeling, nddata, visualization | Astropy module identity | Import/class identity checks; not independently validated workflows |
| convolve | Rust FFT for bounded finite signed/nonnegative kernels, including compatible Ricker filters; weighted NaN/mask interpolation remains nonnegative-only | Differential multidimensional, boundary, dtype, input state, signed normalization/conditioning, warnings/failures |
| convolve_fft/kernel classes | Astropy objects | Re-export compatibility, no acceleration claim |
| [interpolate_replace_nans](benchmarks/development250/PROOF.md) | Rust evaluates eligible neighborhoods in the original data. Unsupported callbacks, masks, data and empty support go to Astropy. | Byte comparisons for 1D–3D outputs, input ownership and mutation, boundary handling, signaling NaNs, callbacks, failures, real images and a six-frame cube |
| FlatwCDM distance integrals | Rust fixed-order quadrature with guarded fallback | Parameter/redshift property tests, derivative/distance identities, units, serialization |
| FlatLambdaCDM / Planck / WMAP | Rust radiation and neutrino integrals; selected known-model ages use a scalar reference anchor | Realization, density, derivative, serialization and domain tests; other cosmologies reference |
| MAD/mad_std (global/int-axis), default/mean/MAD sigma_clip, global clipped summaries | Rust selection/reduction with guarded fallback | Differential/property tests, exact masks/copy state, bound tolerances |
| biweight_location/midvariance/scale | Rust selection and weighted reductions with guarded fallback | Scalar/MAD degeneracy, tuning/initial estimates, modified sample size, masks/NaNs/failures and error-policy tests |
| bayesian_blocks (events) | Reference validation/prior preparation and Rust dynamic programming | Byte-identical edge selection, duplicate aggregation, explicit count mutation, priors/ties, custom-fitness and boundary failures |
| histogram/calculate_bin_edges | Guarded uniform unweighted Rust counts against reference edges; named blocks can compose the existing guarded DP | Exact integer membership/counts, byte-identical edges, endpoint neighbors, callback/protocol state, reference weights/density arithmetic |
| SigmaClip and SigmaClippedStats | Original objects with opt-in global Rust iteration | [Clipping state and storage](sigma-clip.md) include exact bound bytes, masks, ownership, iteration counts and tested fallbacks. Axis and grow calls remain in Astropy. |

The [project-balanced engineering corpus](workflow-mix.md) defines an explicit
test denominator, with equal weights chosen as a balancing assumption. It is
not a population-usage survey. Neither an 80–90% common-function fraction nor a
90% workflow result is established. Counting delegated APIs would exaggerate
independent coverage.

## Validation assumptions

Recorded differential evidence uses the locked Astropy 7.2.4 / NumPy 2.5.5
reference on CPython 3.12.16, Linux x86-64. CI configuration also targets Python
3.11 and 3.13; this local run does not establish that matrix has passed. Numerical
arguments assume ordinary IEEE-754 binary64 arithmetic with round-to-nearest,
no fast-math, and the module-specific NumPy error-policy guards. Other CPU/libm
builds and future dependency versions require renewed validation. Sufficient
address space and memory are assumed; allocation/resource-exhaustion failure
equivalence is not established. Benchmark estimates are preflight checks, not
an operating-system memory limit.

Inputs, their metadata, global registries, frame graphs and loaded code must
remain stable throughout each public operation. Native snapshots protect Rust
reads; output construction can still read original Python containers afterward
and does not provide an atomic container snapshot. Custom implementations are accepted
only where a documented guard selects the reference; arbitrary in-memory
monkeypatches are not a proven equivalence domain. Each module defines its own
dtype, shape, size, parameter and conditioning restrictions. The rollback backend
provides the original implementation for workflows outside those restrictions.

## Observable parity and classification

1. **Reference reuse:** For a forwarded module identity, calling the same function
   with the same input/state runs the reference itself. This establishes behavior
   by construction for that route, conditional on correct dispatch/import
   aliasing. It does not formally prove all wrappers select that route correctly.
2. **Mathematical reasoning:** Convolution padding/cropping identities and
   FLRW's distance integral describe the same exact-arithmetic problems.
   These identities are not a proof of compiled machine-code equivalence.
3. **Empirical validation:** Deterministic cases, seeded random samples and
   Hypothesis tests compare reference and candidate values, units, dtype/shape,
   exact mask membership, warning/exception classes/messages and mutation/copy
   behavior. Benchmarks run correctness gates and audit backend selection.
4. **Unresolved:** No exhaustive proof covers every float, CPU/NumPy build,
   transform size, quadrature parameter or threshold. Module contracts quantify
   numerical tolerances and explicit gaps. A failed empirical check is a defect
   or a reason to narrow dispatch, not a reason to label the result equivalent.

The reference backend can be forced per context or process for rollback and
A/B investigations. The native extension copies arrays before releasing the
GIL; another Python thread cannot mutate those owned snapshots. Mutating the
same input concurrently during the public operation is outside the supported input
state, as for most NumPy/Astropy operations. Native entry points are private;
public wrappers enforce astronomical domains and native bindings additionally
validate dimensions/lengths/bounds before indexing.

## New robust-statistics obligations

[Robust estimator and Bayesian Blocks contracts](robust-statistics.md) define
separate numerical and state obligations; broad API export does not establish
native-domain coverage. Biweight location, midvariance and scale retain their
exact-arithmetic formulas. Median/MAD selection and ordered weighted sums are
independent kernels. Numeric tests use `rtol=2e-12, atol=2e-12`; rejection-edge and
ill-conditioned denominator guards select Astropy. A global condition-number /
roundoff bound, and exhaustive floating classification parity, remain unresolved.

For event-mode Bayesian Blocks, nonnegative integer suffix sums are exactly
representable under the supported total-count bound of `2**48`, assuming ordinary
IEEE-754 binary64 arithmetic. Prior and input preparation use Astropy, including
its in-place zero addition to explicit count arrays. Rust's recurrence selects
predecessors; returned edges index the same Python-created edge array. Thus edge
bits are preserved **conditional on selecting the same predecessors**, which is
tested but not formally established for every input. Logarithm rounding and
propagated best-score errors still need a rigorous recurrence-level bound. [Functional pruning](benchmarks/development261/PROOF.md) delegates ambiguous
traceback decisions and the reference's special full-split boundary.
No native speed claim covers custom fitness classes, regular events, measured
points or datasets outside the stated event-count/time domain.

Rust indexing reviews also distinguish integer/permutation reasoning from full
wrapper parity. Signed keys use a monotone sign-bit transform; unsigned and
boolean keys retain unsigned order, including full-width uint64. Stable byte
passes visit the last column first to preserve lexicographic priority and tie
order; skips of constant bytes are identity passes. These are mechanical
exact-integer arguments, not machine-checked proofs of the implementation. Table
containers, masks, metadata and output construction remain reference-backed.
TAN projection identities describe the same real-valued transform, while their
floating error budget remains empirical. Time string assembly and direct datetime64 counts use integer work on
ERFA-produced calendar fields; leap-second, time-scale and rounding semantics
remain reference responsibilities. The Gregorian-era conversion uses bounded
i128 intermediates and retains the current NumPy int64 wrap/NaT interpretation;
this is not an approximate JD-to-nanoseconds conversion. These arguments are not machine-checked
proofs of the compiler, PyO3/NumPy bindings, or every Python state transition.

## Storage and identity limits

Native NumPy arrays can use Rust-owned capsule storage or views of that storage.
Their `.base` chains, `OWNDATA` flags and allocation graphs can differ from the
reference even when values, dtype, shape and writeability agree. Exact storage
identity is an unresolved observable parity gap; it is not covered by numeric
parity passes. Tests check specified caller-buffer mutation/aliasing behavior
where public copy options apply, input alignment and snapshot safety. They do
not establish identical allocation internals for every returned array. Public
accelerated container subclasses, the local NativeTableGroups object, private
format classes and serialized pickle bytes also have the module-specific
identity gaps described in their contracts.
Warning source filenames/line numbers, exception tracebacks and call-stack
introspection can also differ; category, message and warning-count parity are
the tested warning/error contract. Use the reference backend when these
implementation-level observations matter. For exact reference class, registry
container and call-stack identity, use the original Astropy imports: disabling
native work does not replace already-created local subclasses.

### Historical malformed convolution-call gap in 0.6

The frozen 0.6 implementation does not preserve every argument-binding failure.
For example, `astropy.convolution.convolve()` raises `KeyError('array')` from
its `support_nddata` decorator, while `rastropy.convolution.convolve()` raises
Python's missing-arguments `TypeError`. This is a real exception-contract gap,
independent of numeric convolution parity. The 0.7 wrapper now routes malformed
calls through the original decorated entry point; its
[focused tests](../tests/test_convolution_deep.py) do not change measured 0.6
artifacts or establish complete call-boundary equivalence. Valid NDData inputs
still require their existing reference path.

The retained [42-probe malformed-call audit](parity-audits/malformed-calls-0.6.json)
found 39 exact exception/warning matches and three convolution differences
across 14 free functions. Its [probe source](parity-audits/malformed-calls-0.6.py.txt)
checks the frozen implementation/native hashes before and after execution.
These deliberately small probes cover missing arguments, an unknown keyword
without required arguments, and excessive positional arguments. They establish
neither completeness of error coverage nor equivalence of valid inputs.

### Historical join gaps and 0.7 state validation

The frozen single-int64 join path restores `keep_order` by sorting native
indexers before construction. Astropy instead temporarily adds an input
ordering column while copying column metadata, removes it, then merges table
metadata. A metadata object's `__deepcopy__` can observe this difference and
produce different output metadata. Matching final rows and ordinary metadata
does not establish parity for these callbacks. The earlier
[multi-key join candidate](prototypes/catalog-joins/README.md), now integrated
into the 0.7 tree, reproduces the
temporary state and cleanup, with dedicated success/failure/shared-input tests;
the measured 0.6 build remains unchanged.

Reflectively replacing a key column's cached information object can also alter
Astropy's sortable arrays while retaining the exact Column class. Frozen 0.6
does not detect this. A bounded, natural-threshold counterexample with 8,192
input rows produces descending reference rows and ascending native rows. The
0.7 guard checks canonical cached-info types before any eligibility getter
and delegates detected custom state. Ordinary public `.info = ...` assignment
canonicalizes the information class and is a different case. Arbitrary private
storage changes and global implementation mutation remain separate assumptions.

The [differently named-key extension](prototypes/alias-joins/README.md) preserves
another observed detail of Astropy 7.2.4: its right temporary key table remains
alive during payload construction, then is released before output sorting and
table-metadata merging. An initial isolated revision released it too early;
the retained weak-reference counterexample exposed the difference. The final
prototype preserves that lifetime and calls the original key-preparation
helper once, including duplicate-key reference continuation. Its retained
463-case record identifies the earlier prototype; the integrated 0.7 tests
include [named-key](../tests/test_join_alias_keys.py) and
[lifetime/error](../tests/test_join_alias_lifetime.py) cases. This is bounded
empirical validation, not a proof for arbitrary finalizers or all Python state,
and does not change frozen 0.6.

Fresh ordinary Table inputs exposed another observable transition:
`Table.__len__` lazily stores `_first_colname`. Early length checks made
named-key preparation and grouped/unique metadata-copy callbacks see that cache
before the reference would create it. The 0.7 guard/encoding preparation now
reads canonical column lengths without materializing the Table cache, then
retains length reads at their reference construction stages. The
[44 cache regressions](../tests/test_table_lazy_cache.py) compare raw cache and
canonical info slots, callback order, input identities/bytes, outputs, warnings
and exception chains. They use fresh constructors without pre-reading length
or deleting private fields. This closes the observed cases, not every possible
lazy-state or metadata-callback equivalence obligation.

## Ongoing acceptance requirements

Before extending acceleration, define its domain and error budget; add
adversarial differential cases and specified failures; check classification
boundaries and state; demonstrate actual native dispatch; profile and run full
reference baselines. For broader equivalence, prove arithmetic error bounds or
retain reference fallback for sensitive domains. For the 90% target, gather a
representative, weighted corpus of astronomer workflows. Report end-to-end
speedups and regressions on that corpus rather than extrapolating one hot kernel.

The expanded source also verifies native buffer alignment before constructing
Rust slices. Public wrappers normalize contiguity/alignment as needed; float64
statistics preserve original byte order in clipped array outputs. Private native
entry points reject unaligned buffers rather than relying on NumPy contiguity
flags, which do not guarantee alignment. Outputs and detached computations own
their allocations. Buffer tests cover every native array argument.


## 0.4 grouped, histogram and signed-filter domains

[Grouped reductions](grouped-statistics.md) originally operated on ordinary 1D float64
Columns and supported partitions (at least 128 groups, each 1–4096 rows). The
wrapper routes each payload separately: Quantity, MaskedColumn, mixins, custom
reducers and unsupported dtypes remain reference work, even when a neighboring
Column runs natively. Median/min/max have exact empirical value/zero-sign
targets; variance/std have an explicit floating tolerance and conservative
constant/offset guards. Their pairwise reduction reasoning is not a uniform
floating error proof. Class identity of local `.groups` objects differs from
reference TableGroups, while keys/index object identity is retained.

[Histogram domains](histogram.md) distinguish exact integer counting from
floating preprocessing. Uniform unweighted counts use the actual reference
edges and correct every initial index estimate with edge comparisons; final
membership is not a rounded-grid approximation. Counts are compared exactly,
and edges are compared byte-for-byte. `calculate_bin_edges` keeps reference
numeric rules. Named `blocks` may compose guarded Bayesian edge selection, whose
partition proof obligations still apply. Weights use reference paths; density
normalization/counting arithmetic remains NumPy's, including when adaptive edge
selection used native DP. Other rules, custom callbacks, array protocols and
unsupported arguments are delegated rather than counted as new algorithms.

[Signed convolution](convolution.md) expands finite or explicit-fill filtering
with L1/normalization-condition guards. Compatible reference Ricker kernel
objects can now feed this path; kernel construction and general wavelet
transforms are not new native implementations. NaN/mask **interpolation with a
signed kernel remains reference** because cancellation invalidates the positive
support argument. Bounds on L1 norm and L1/abs(sum) reduce conditioning risks;
they do not prove a universal FFT rounding bound. Output error budgets scale
with the documented kernel factor and input magnitude.

## 0.5 integer catalog grouping domain

The [table contract](table.md) now admits one to eight distinct named columns
for grouping and uniqueness, each a one-dimensional boolean or signed/unsigned
integer of 1, 2, 4 or 8 bytes, at the existing 4,096-row threshold. Native-endian
uint64 key words retain every bit; no floating encoding is used. Stable radix
ordering processes keys from last to first, making the first name primary and
preserving input order for complete-key ties. The original single-int64 path is
retained. Rust snapshots aligned contiguous buffers before releasing the GIL;
public normalization accepts non-native endian, read-only and strided keys.

Actual key masks, table indices, custom subclasses/mixins, external key arrays
or Tables, repeated names and unsupported key/options retain reference routing
and specified failures or argument-state effects. At that 0.5 revision, joins
still required one unique int64 key per input; the 0.7 domain below supersedes
that restriction in the current tree.
Reference construction still manages original dtypes, byte order, units, masks
and metadata. Local class/storage/group-object identity and serialization gaps
remain as documented above; integer-order reasoning does not discharge these
state/container obligations.

Differential and private-buffer tests validate the admitted routes empirically,
including full-width IDs and key-priority/tie cases. The observed all-band
photometry source/band grouping is newly eligible; the
[multi-key benchmark evidence](benchmarks/multikey/results.md) records its measured results.
Earlier reports retain their original implementation attribution. Neither a
native route nor this selected corpus establishes a usage coverage percentage
or a 100× workflow claim.

## 0.6 float32 and adjacent-run development domain

Ordinary float32 Columns now have separate guarded native median/std/var/min/max
reductions on NumPy 2.5.5 with its default ufunc buffer and error policy. The
domain, staged arithmetic, underflow guards and exact-bit empirical target are
specified in the [float32 contract](float32-design.md). Passing finite tests is
not an exhaustive proof across values, builds or hardware. Other configurations
and numeric rejections retain full-column reference evaluation.

Integer grouping can compress adjacent equal complete-key runs before the same
stable radix sort and expand original spans afterward. A full exact key scan,
rather than the dispatch sample, establishes the partition. Equal nonadjacent
runs merge without reordering ties. The [table contract](table.md) gives the
integer-order argument and remaining container/state obligations. Archived 0.5
benchmarks and wheels do not contain these 0.6 paths.

## 0.7 integer joins and version-specific ordering

The current [table domain](table.md) accepts one to eight named boolean/signed/
unsigned integer join keys with matching kind/width on each side, either shared
names or paired `keys_left` / `keys_right` aliases. Unique complete keys use
integer group endpoints. Linear duplicates additionally require NumPy 2.5.5,
Astropy 7.2.4, 64-bit `np.intp` and the ranked native binding, with at most
`2**31 - 1` rows per side. For every complete key, at least one side must have
at most one row; otherwise the original matcher handles the whole join.
This bounds admitted output by the combined input size. Existing nonempty,
8,192-combined-row, container, mask, option and canonical-info guards still apply.

The [Rust port](../rust/src/table_duplicates.rs) follows the pinned **generic
structured-array** index introsort, including insertion and heap branches, then
Astropy's per-side scan/output order. Complete-key ranks preserve comparison
signs, but the unstable sort starts from identity row indices, not stable-group
order or NumPy's numeric/SIMD argsort. The
[source audit](prototypes/duplicate-join-design/README.md) retains exact upstream
commits, licenses and the control-flow argument. The
[native/public differential tests](../tests/test_table_ranked_native.py) compare
actual permutations/indexers and resulting tables; this is empirical evidence
plus a mechanical comparison/order argument, not machine-checked proof of the
compiler, FFI, allocations, all custom Python state or future NumPy dispatch.
Other dependency versions and many-to-many duplicate joins retain reference
matching. No 0.7 timing, final-wheel validation or population-coverage conclusion
is supplied by this domain declaration.

## Exact integer gates and historical evidence

The benchmark gate compares bool, signed-integer and unsigned-integer arrays
using `numpy.testing.assert_array_equal`, with dtype/shape checks and no float
conversion. `assert_allclose(..., rtol=0, atol=0)` is insufficient: it can promote
int64 to float64 and hide identifiers differing by one above 2**53. Group keys,
row indexers and histogram counts must retain their integer bit-level values.
Floating and complex outputs keep their separately declared numerical budgets;
that tolerance must not be repurposed for IDs or counts.

The original 0.3 wide-ID reports used the weaker integer gate. A
[supplemental strict replay](benchmarks/catalog/strict_integer_replay.json)
rechecks all six recorded medium/large group/unique/join fixtures under the new
exact gate, using the original 0.3 wheel, matching native binary and Python
sources, dependency versions, seeds and sizes. The replay verifies unchanged
fixture ASTs against the archived source and embeds its reproducer and hashes.
All six pass. It is empirical verification of those fixtures, not a new timing
experiment, a universal integer proof, or a rewrite of the archived reports,
source manifests, confidence intervals or performance verdicts.

## Working-tree storage corrections after 0.12.1

Equal values alone did not establish the public array contract. A stronger
observer reproduced different ownership for native uniform-histogram counts,
datetime64 results, and copied sigma-clipping masks. The working tree now gives
histogram counts and accepted datetime64 results ordinary NumPy ownership in
their final shapes. Masked clipping follows Astropy's `masked_invalid` and mask
update sequence, preserving raw-mask views and sharing across both copy modes.
Unicode time output, numerical kernels, admission guards and fallback branches
retain their previous implementations. No Rust binary or dependency changed.

The new [histogram](../tests/test_histogram_ownership.py),
[time](../tests/test_time_storage_ownership.py),
[mask](../tests/test_sigma_mask_storage_ownership.py) and
[checker](../tests/test_assert_parity_storage.py) regressions contain 166 cases.
They exercise actual native dispatch, values, dtype, strides, five flags, base
chains, resize outcomes, input/output sharing, cache invalidation and specified
failures. Masked-input clipping with `copy=False` can mutate its input mask in
Astropy; the tests compare independent inputs and their observed transitions
rather than incorrectly requiring immutability.

The generic benchmark gate now checks strides, C/F contiguity, ownership,
writeability, alignment and direct dtype metadata before stripping Quantity,
Column or masked-array wrappers. It also compares raw mask representation and
storage. FFT algorithm controls reconstruct an owned C-order result inside
their timed callable to match `convolve`; their copy cost is included.
Historical gates and measurements keep their original source identities.

These are empirical corrections and selected observations, not a uniform
all-state proof. The generic checker does not establish complete base/alias
graphs or recursively compare structured-field metadata. Metadata equality can
execute user code; ambiguous or caught failing equality rejects the gate, while
custom equality returning true is not a proof of arbitrary object equivalence.
Allocation-failure timing, concurrent mutation and every hidden/FENV state
remain outside the proved scope. The generic runner still gates initial outputs;
only separately documented experiments retain and validate every timed output.
Additional copies/scans change allocation and runtime, so affected performance
claims require fresh measurements of the corrected source.


## Original aggregate function ownership in the working tree

`accelerate_binning_pipeline()` reaches held original aggregate aliases by
owning the same Function object's code for the scope lifetime. It checks the
pinned single-statement AST change and retains all 30 other statement ASTs and
locations, the original globals/defaults, original classes and reduction code.
The added weak-owner helper lives in code constants; no helper global is
injected. Inactive/foreign frames retain the original loop even after exit.
The [Lightkurve contract and benchmark](lightkurve-benchmarks.md) document exact
admission, passive policies, lifecycle errors and bounded preparation reuse.

Fresh complete observed unfolded Lightkurve 2.6.0 default and 20-minute
(default-mean) cases pass A/A/R typed-payload checks, with 462 references per
case. Original reader quality behavior, all 25 input/27 output columns, BKJD,
quality-mask metadata, headers and specified observations are retained. Both
candidate calls record four native indexed gathers and two gap workpoints;
only the 20-minute case actually accepts native gap blocks. Targeted cohorts
passed 457 core checks and 106 optional-profile checks before the separate CLI
source-root integration patch. Its separate 11 focused checks passed, including
both observed cases. Both fixed 42-call timing matrices retained complete
selected parity but failed the A/A stability screen; neither qualifies a speed
claim. The [closed evidence](benchmarks/development202/REPORT.md) retains all
samples and failed earlier cohorts.

These are empirical finite-fixture results. Class/storage/metadata/alias/native
and restoration facts are source-bound producer observations; independent byte
readers validate saved typed payloads and manifests. They do not reconstruct
arbitrary Python object graphs or prove every possible domain input equivalent.
Unknown callbacks use the literal gap at the same workpoint; earlier native
index work may already have occurred. Calls failing before the gap are not
counted by scope records. Copied contexts can carry activation capability.

The immutable source caches retain no user arrays or bin results. Source/class/
function/binding changes decline reuse; owners still have fresh weak helpers,
code and counters. This policy assumes stable ordinary runtime/input state.
Added code constants/locals and traceback/reflection differences, full FENV/errno,
allocation/GC/refcount timing, concurrent mutation and signals remain unresolved.
Unfolded observations do not establish folded/TESS/multi-product or absent-error
whole-workflow parity, a selected Kepler-69 vote, a release or the 100×/90% target.
