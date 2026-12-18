The working tree accelerates gap masking and indexed slicing in supported
Astropy time-series downsampling calls, including the default mean. Explicit
`np.nanmedian`, `np.nanmean`, `np.nanstd` and `np.nanvar` callbacks can use grouped Rust
reductions. Astropy still constructs the original `TimeSeries`,
`BinnedTimeSeries`, time bins, columns, units and metadata.

```python
import numpy as np
from astropy import units as u
from astropy.time import Time
from astropy.timeseries import TimeSeries
from rastropy.timeseries import aggregate_downsample

series = TimeSeries(time=Time("2024-01-01") + np.arange(1280) * u.s)
series["flux"] = np.sin(np.arange(1280) / 100) * u.electron / u.s
binned = aggregate_downsample(
    series, time_bin_size=10 * u.s, aggregate_func=np.nanmedian
)
```

Existing original imports can use the explicit context:

```python
from astropy.timeseries import aggregate_downsample
from rastropy import accelerate_downsampling

with accelerate_downsampling() as scope:
    binned = aggregate_downsample(
        series, time_bin_size=10 * u.s, aggregate_func=np.nanmedian
    )
print(scope.snapshot())
```

This context temporarily owns only `astropy.timeseries.downsample.reduceat`.
Previously imported aggregate functions resolve that helper through their
original module globals. The public Rastropy facade creates a scope for explicit
supported callbacks, or reuses an existing one. The public facade also admits
the default callback for its upstream gap/index helpers, while keeping Astropy's
optimized `nanmean_reduceat` unchanged. The explicit context above accelerates
reductions alone. Imports install no patch. A separate
[`accelerate_binning_pipeline(mean=True)` context](lightkurve-benchmarks.md) reaches
prebound original aggregate aliases inside unchanged Lightkurve. Its current 203
mode adds Rust default-mean preparation while retaining classes and the genuine
NumPy division/NaN/mask tail; RMSE/nanstd remain Original. `mean=False` selects
gap/index work without installing a new default-mean owner. This does not change
the facade's automatic default reducer or the public legacy reduction-only
context above. Historical202 observed correctness and inconclusive measurements
belong to the older gap/index-only source, separately from the facade's eight
presets and the new [twelve generated component cases](default-mean.md). The
motivating explicit-median recipe is Astropy's
[time-series analysis example](https://github.com/astropy/astropy/blob/v7.2.4/docs/timeseries/analysis.rst).

The gap path preserves Astropy's two-part Time arithmetic and exact resulting
longdouble arrays. Genuine NumPy searches locate the original strict open-gap
boundaries; Rust clears their integer interval union. Including validation and
searches, this replaces repeated O(NG) full-row comparisons with
O(N+B+G log N) work for N rows, B bin edges and G positive gaps. No timestamps
are rounded to float64 and no small gap is ignored.

Index relabeling uses a dense inverse map in the existing sorted-key order.
It retains genuine key-data slicing, original index objects and fresh owning
row arrays, replacing Python row lists/dictionaries with bounded native storage.
For Lightkurve callers, the standalone slicing scope can now recognize
`bkjd` and `btjd` when the pinned `lightkurve.time` module is already loaded.
It shares the binning code's source and live-class checks. The factory never
imports the optional dependency. An unavailable or changed format delegates
to Astropy. The [mission tests](../tests/test_mission_epochs.py) compare both
Julian-date components, index rows, subsequent queries and restoration.
The [Kepler-69 notebook](benchmarks/development214/REPORT.md) exercises this
path together with clipping and transit search.

Both mappings are O(N+K) on the usual average-case dictionary model.
The time-series facade manages `SlicedIndex.replace_rows` automatically.
The standalone `rastropy.accelerate_indexed_slicing()` context also wraps
`Table._new_from_slice` to [convert row lists once](benchmarks/development336/PROOF.md).
Pass `lists=False` for index relabeling alone. Custom slicing
callbacks and changed supported Time formats delegate before native relabeling,
preserving the reference callback order and specified failures.

The facade’s whole-pipeline admission requires an exact ordinary original `TimeSeries`,
builtin unmasked Time format, plain metadata, ordinary one-dimensional numeric
columns, a positive scalar standard time-unit Quantity and no explicit custom
edges. Runtime/source/thread/numerical controls must be admitted. Gap and index
helpers each have a 128 MiB native payload bound and a nominal 10m-row bound;
the byte budget must also fit. Process RSS includes further original copies
and caller objects. Unsupported domains use the original path.

The following table describes the additional **reduction** admission rules.

| Property | Rust admission |
| --- | --- |
| Reference | CPython 3.12, Astropy 7.2.4, NumPy 2.5.5, PyERFA 2.0.1.5, GNU/Linux x86-64 |
| Callbacks | Exact original `np.nanmedian`, `np.nanmean`, `np.nanstd` or `np.nanvar` |
| Float inputs | One-dimensional float32/float64 NumPy arrays without dtype metadata. Scatter also accepts ordinary unitless floating Columns |
| Integer inputs | Exact ordinary non-unit Astropy `Column`; median only; each value within ±2⁵³ |
| Layout | Median admits endian conversion, ordinary strides and read-only inputs through an internal owned pack; mean requires native endian floats |
| Partition | Exact native, aligned, contiguous `np.intp` starts, strictly increasing from zero; final stop is input length |
| Size | At least 64 groups, at most 1,000,000 groups and 10,000,000 rows; combined native input snapshots at most 128 MiB |
| Segment size | At most 4,096 samples per group for scatter. The other callbacks use the overall limits |
| Values | Signed zeros, quiet NaNs, and finite magnitudes in [10⁻³⁰, 10³⁰] for float32 or [10⁻¹⁰⁰, 10¹⁰⁰] for float64 |
| Numerical controls | Default NumPy error policy, nearest rounding, masked traps, DAZ/FTZ off, ordinary warning machinery, verified bindings and sources |

Infinity, signaling NaNs, subnormal or out-of-range values, subnormal results,
custom callbacks, masked/subclassed inputs and unsupported metadata delegate.
Integer and byte-swapped means use the complete original loop: converting first
changes NumPy's reduction order for some long groups. Eighteen cancellation
regressions retain the four failures that exposed this issue and verify the
conservative fallback. No length threshold is used to guess safe casting.

For scatter, `aggregate_func=np.nanstd` or `aggregate_func=np.nanvar`
uses two passes with the original positions of missing samples. With
ordinary warning handling, Astropy processes all-NaN bins in order to
preserve warning locations, NaN values and exceptions. Entirely missing
series and custom warning handlers use the original loop. Empty intervals
keep Astropy's mask or Quantity fill. See the [Kepler-69 comparison](benchmarks/development321/README.md#kepler-69)
and [numerical limits](benchmarks/development321/PROOF.md).

For mean and median an all-NaN group normally delegates the complete operation before native
floating-point arithmetic. The exact leading warning-ignore rule in the
official Kepler recipe permits a median path that executes the first all-NaN
group through the original helper, retaining its registry transition, and
copies the remaining groups' last source NaN words. Different warning rules or
callbacks delegate. This special case does not apply to means.

Scopes are single-use and main-thread/context owned; nesting, reuse and foreign
exit are rejected. Exceptions restore the owned helper. Background or foreign
contexts, disabled/non-auto backends, changes to guarded bindings and profilers
use the reference path. Inputs and metadata must remain stable throughout the call.
The bridge snapshots native inputs under the GIL before Rust runs without it;
this does not establish atomicity against arbitrary concurrent mutation.

The [gap/index report](benchmarks/development201/REPORT.md) and
[reduction report](benchmarks/development200/REPORT.md) separate finite
differential validation, source reasoning and unresolved obligations. Exact
retained numerical bytes, public descriptors, warning observations and selected
input/restoration state are empirical evidence. Full FENV/errno, hidden state,
temporary object graphs, allocation/refcount/GC timing, asynchronous signals,
arbitrary reflection and whole-domain numerical equivalence remain unproved.
The runtime must remain unmodified: selected source/binding checks do not
authenticate every transitive NumPy helper's in-memory implementation. For
example, changing `np.sum.__wrapped__.__code__` without replacing its dispatcher
is not fully guarded or validated.
Returning from an unsupported native arithmetic result can precede a reference
fallback; its additional floating-status effects are an explicit gap.

These are experimental source-tree additions to 0.13.0, with a separately
recorded native binary. They have no new installed-wheel or full-suite
acceptance. Private reduction timings cannot count as complete public workflow
or population-coverage results. The project's 100×/90% target remains unmet.


## Current 203 default-mean scope

The separate `accelerate_binning_pipeline(mean=True)` route recognizes the same
original `nanmean_reduceat` function by identity and replaces only preparation
through the owned `reduceat` binding. It does not replace that function's code,
change `aggregate_func=None` to explicit `np.nanmean`, or redefine the legacy
reduction table above. Its1-to1,000,000group domain includes the actual20-bin
case; legacy explicit reducers still have their64-group threshold. Exact
ordinary unmasked/masked float32/float64 payloads in either byte order can reach
the new kernel; integer Columns and other unsupported domains run Original.

[Default-mean contract](default-mean.md) separates its copied-first/pairwise-tail
source argument, tests and diagnostic workflow/benchmark outcomes. The broader
core run retains one unresolved strict floating-state failure. The native
limit is10mrows/1mgroups/128 MiB requested extra buffers; caller data, Python
objects and original temporaries are additional. The separate 384 MiB process
policy can refuse a case well below those nominal maxima. The 24 selected
FENV/real-errno checks do not establish universal floating-state or private-graph
equivalence. Existing202 archives and results remain unchanged.
