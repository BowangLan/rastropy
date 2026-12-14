# Global and exposure-stack clipping on Astropy objects

Keep existing imports, objects and public signatures. Opt in around the
analysis on the main thread. The scope restores the class methods on exit.

```python
import numpy as np
from astropy.stats import SigmaClip, SigmaClippedStats
import rastropy

sky = np.random.default_rng(11).normal(1000.0, 5.0, 100_000)
sky[::79] += 250
pixels = np.ma.MaskedArray(sky, mask=np.arange(sky.size) % 97 == 0)
clip = SigmaClip(sigma=3.0)
with rastropy.accelerate_sigma_clip() as run:
    flagged, low, high = clip(pixels, return_bounds=True)
    background = SigmaClippedStats(pixels, stdfunc="mad_std")
    print(background.median(), background.std(ddof=1))
print(run.accepted, run.declined, run.restored)
```

The [Astropy SigmaClip API](https://docs.astropy.org/en/stable/api/astropy.stats.SigmaClip.html)
defines output shape and copy behavior. The original
[SigmaClippedStats](https://docs.astropy.org/en/stable/api/astropy.stats.SigmaClippedStats.html)
constructor applies its mask and mask value and calls the same object.
For eligible stacks, [five summary methods](exposure-reductions.md)
can also run in Rust. The `reductions` counter tracks those calls.
The `accepted` and `declined`
counters cover global clipping. The separate `stacks` counter records
accelerated leading-axis calls. Growing masks, empty arrays and fully
masked arrays stay in Astropy. Use `rastropy.capture_dispatch()` to
audit the global branch, including fallbacks. Use
`rastropy.use_backend("astropy")` or `RASTROPY_DISABLE_ACCELERATION=1` to
force the reference branch. Direct function routes have a
[separate contract](statistics.md).

## Exposure stacks

For a cube with exposures on axis zero, compute a mean and population
standard deviation at each detector position.

```python
import numpy as np
import rastropy
from astropy.stats import SigmaClip

cube = np.random.default_rng(242).normal(1100.0, 3.0, (6, 256, 256))
cube[0, 40, 70] += 1000
clip = SigmaClip(sigma=2, maxiters=1, cenfunc="mean", stdfunc="std")
with rastropy.accelerate_sigma_clip() as run:
    values, low, high = clip(cube, axis=0, copy=False, return_bounds=True)
assert values.mask[0, 40, 70]
assert np.shares_memory(values, cube)
print(run.stacks)
```

The scope works with original Astropy functions and existing instances,
including calls inside [CCDProc](https://ccdproc.readthedocs.io/en/latest/api/ccdproc.combine.html).
`rastropy.stats.sigma_clip` also works directly without a scope.

| Reducers | Type | Iterations and visible state |
|---|---|---|
| `"mean"` and `"std"` | float32 or float64 | One to 1,000 passes or convergence. The reduced dimension disappears. Object state stays unchanged. Unmasked output with `copy=False` edits the input. |
| `np.ma.mean` and `np.ma.std` | float64 | One pass. Bound arrays have a singleton leading dimension and explicit masks. The instance stores the bounds and records one iteration. |
| `np.mean` and `np.std`, or `np.nanmean` and `np.nanstd` | float64 | One pass. Same state transitions with ordinary bound arrays. |

Callable pairs create a fresh array for unmasked results even with
`copy=False`. The [adapter](../src/rastropy/_sigma_axis.py) accepts
ordinary NumPy arrays in native aligned C order without dtype metadata.
Use 2–4 dimensions, 2–64 exposures, at least 1,024 positions and
4,096–67,108,864 total elements. The axis must be the integer 0 or
`-data.ndim`. Use exact boolean flags, `grow=False` and finite
thresholds in [10⁻⁶, 10⁶]. Float64 nonzero magnitudes must lie in
[10⁻¹⁰⁰, 10¹⁰⁰]. Float32 allows finite normal values and zeros.
Masked inputs, NaNs, different axes and other callbacks delegate.
The [Rust kernel](../rust/src/sigma_axis.rs) holds the GIL during
its read lease. Avoid concurrent writes. The version and numeric
policy requirements match the global path below.

See the [detector study](benchmarks/development242/REPORT.md) for
[parity checks](benchmarks/development242/PROOF.md) and
[replay](benchmarks/development242/REPRODUCE.md).

## Scope and assumptions

The [Python adapter](../src/rastropy/_sigma_scope.py) temporarily replaces
`SigmaClip._sigmaclip_noaxis`, `_sigmaclip_fast` and `_sigmaclip_withaxis`.
On the supported NumPy profile it also wraps `SigmaClippedStats.mean`,
`median`, `std`, `var` and `sum`.
A new scope is required for each entry.
Nested or off-main-thread entry fails. Other threads and independent
contexts see the descriptor but use the original implementation. An
inherited context can use it on the owner thread until exit. A replacement
installed by another party causes a restoration error and stays in place.
Private descriptor identity and stack traces can therefore differ during
the scope. Avoid concurrent patching, concurrent changes to buffers or
objects, and observers expecting intermediate per-pass state. The
public `SigmaClip.__call__` and pre-existing instances retain their identities.

The following limits apply to the global branch.

* Linux x86-64 with round-to-nearest, masked floating exceptions and
  gradual underflow, Astropy 7.2.4, NumPy 2.5.5 with default error policy
  and buffer size 8192. The named functions must resolve to the expected
  NumPy or Astropy reducers. Entry checks installed Python source code and
  defaults. These checks assume ordinary, unmodified libraries and global
  bindings. They do not authenticate a distribution.
* Exact original class with the standard scalar state, no extra instance
  fields, `grow=False`, boolean output controls, global clipping, center
  `mean` or `median` and scale `std` or `mad_std`. Effective lower and upper
  multipliers are ordinary integers, floats or NumPy scalars matching the input precision in
  [10⁻⁶, 10⁶]. The effective iteration limit is an integer from 1 through
  1,000 or positive infinity from Astropy's constructor normalization.
  Unlimited calls that reach the safety cap restart on Astropy.
* An ordinary ndarray or standard MaskedArray after Astropy input
  conversion, or an exact Astropy `Quantity`. Both byte orders are
  eligible. No dtype metadata. At most 10,000,000 elements with at least
  eight eligible values. For float64, nonzero magnitudes must lie in
  [10⁻¹⁰⁰, 10¹⁰⁰]. For float32 the corresponding limits are the binary32
  representations of 10⁻¹⁰ and 10¹². Hidden nonfinite values are allowed.
  Compaction preserves C traversal order. Rust takes a private aligned
  snapshot before releasing the GIL.
* Quantity units must be ordinary Unit, IrreducibleUnit, PrefixUnit or
  CompositeUnit instances. Optional QuantityInfo can contain a name, a
  format, a description and basic nested metadata. Callbacks, populated
  indices, special unit classes, extra attributes and subclasses delegate.
  A masked quantity is a subclass. Lightkurve fills it with NaNs before
  calling the original Astropy function.
* A visible NaN or infinity normally causes reference execution. For an
  ordinary Quantity under a blanket first warning filter that ignores
  every warning, the adapter removes invalid samples before iteration and
  issues the suppressed Astropy warning against its module registry. This
  relies on ordinary CPython warning functions, unchanged filters and the
  pinned Astropy source. An observable warning or warning promoted to an
  error takes the original path. The [tests](../tests/test_quantity_clip.py)
  compare registry changes, exceptions and pre-existing clipping state.
* Unsupported configurations, an empty population at the beginning of a
  pass and rejected numerical cases delegate before publishing state.
  Unexpected resource exhaustion, asynchronous interruption, custom
  allocators, changed third-party bindings and private method calls are
  outside the contract.

## Correctness argument and remaining obligations

Let S₀ be the unmasked finite sequence. Each pass computes the two bounds on
the current sequence Sᵢ, then retains exactly its entries inside the closed
interval in their previous order. Given identical bounds, induction proves
identical survivors, including order and duplicates. A changing pass
removes at least one value. A stable pass counts toward the iteration
total. This proves the loop and termination argument conditional on matching
bounds, normal execution and the same iteration limit.

The [Rust core](../rust/src/lib.rs) selects medians in scratch space so it
never reorders the reduction input. Standard deviation always uses the
arithmetic mean. For byte-swapped data NumPy converts at most 8,192 values
per reduction block on this profile. The implementation uses a separate
pairwise tree for each block of both the mean and the squared deviations
and adds the subtotals in sequence. It rebuilds those trees on the compacted
population each pass. Native-endian input uses a single tree. MAD always
uses its own median, including with a mean clipping center. The [binding](../rust/src/sigma_state.rs) returns the last
bounds, count and, when requested, the surviving sequence. For unmasked
output the adapter makes an owned array of the input dtype. Masked output
uses the final interval on the original data via NumPy, preserving input
masks and `copy=False` sharing. The two policies can differ. In the
[12-value test](../tests/test_sigma_scope.py), 83 drops out of the first
pass and falls inside the second interval. Only the masked result includes
it. If a pass rejects everything and another pass is required, Astropy
performs its own empty reduction, including its warning suppression.

Neither identical floating reductions nor the clipping guard have been
proved for all permitted data. The binary64 guard declines if any value is within
128 × binary64 epsilon × max absolute initial value × max(1, log₂ N) of
either bound. This is a heuristic, especially for cancellation and
asymmetric clipping. The float32 loop uses the pinned reduction tree,
rounds the division by the count back to float32 and declines collapsed
intervals and exact ties. It has no proof for values one ulp away from a
boundary. Quantity bounds carry the original unit without column metadata.
Compact results use a fresh array with the original byte order and pass
through Quantity's view constructor. The [Kepler checks](benchmarks/development214/REPORT.md)
cover both byte orders, compact and masked outputs, 17 observed quarters
and a full tutorial. Equality of masks alone would not imply equality of
returned bounds. The [tests](../tests/test_sigma_scope.py) compare their
bytes and scalar types, the iteration count, repeat calls, storage and
observable mutation separately. Warning categories and text and exception
classes and messages are tested on selected fallbacks. Floating-point
status flags, traceback locations, exact object addresses and arbitrary
user instrumentation are unproved. The [benchmark record](benchmarks/development213/REPORT.md)
documents the observed sample sizes, timings and independent checks.
