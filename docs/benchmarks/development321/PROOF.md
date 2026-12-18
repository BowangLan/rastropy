# What the grouped scatter checks establish

[Table tests](../../../tests/test_grouped_scatter.py) ·
[Time series tests](../../../tests/test_time_scatter.py) ·
[Native implementation](../../../rust/src/nan_segmented.rs) ·
[Astropy table reference](https://github.com/astropy/astropy/blob/v7.2.4/astropy/table/groups.py) ·
[Astropy time series reference](https://github.com/astropy/astropy/blob/v7.2.4/astropy/timeseries/downsample.py)

## Domain

We tested CPython 3.12.16, NumPy 2.5.5 and Astropy 7.2.4 on x86-64
Linux with ordinary nearest rounding, gradual underflow, masked
hardware exceptions, default NumPy errors and buffer size 8,192.
Use the original `np.nanstd` or `np.nanvar` with no supplied options.
They compute population statistics with ddof zero. Each segment has
1 to 4,096 rows. Accept native snapshots of one-dimensional float32
and float64 values, including signed zeros and quiet NaNs of either
sign. Nonzero finite magnitudes must lie within [10⁻³⁰, 10³⁰] for
float32 and [10⁻¹⁰⁰, 10¹⁰⁰] for float64. Reject infinities, signaling
NaNs, exceptional intermediates and unsupported floating-point controls.

The [table scope](../../../src/rastropy/table/grouped.py) requires
at least 128 groups. It handles a plain `Column`, including its metadata,
inside a Table or QTable. A Quantity or MaskedColumn in that table uses
the reference callback. It also accepts a directly grouped plain column
under `columns=True`. Native work takes at most ten million rows and one
million groups per call. Larger table columns use complete-group batches
up to 32 million rows and four million groups. One rejected batch discards
the partial answer. An all-NaN segment delegates the **whole column**
before emitting warnings. Astropy decides how to wrap a callback error,
drop a column or raise under the active warning filter.

The [time series scope](../../../src/rastropy/_timeseries_scope.py)
needs at least 64 groups and uses a single native batch. Astropy passes
plain arrays for the values of Quantity columns. The helper can also
accept ordinary unitless floating columns. It keeps the original binning
procedure and restores the original binding at exit. The first group of
a column uses Astropy to reproduce lazy metadata access. When some groups
contain only NaNs, the helper replays each of those groups at the original
callback site in order, including the first exactly once. The temporary
native NaN placeholder is never the returned value for a replayed group.
A custom warning handler, unsupported output sink or entirely missing
series takes the full reference route. Empty time bins have no segment
and retain the original omission mask or Quantity fill value.

Assume unmodified dependencies, ordinary Python object state, stable
bindings, passive warning delivery, sufficient memory and exclusive
synchronous access on the main thread. Avoid concurrent input or import
changes. The guards inspect selected bindings and types and cannot detect
arbitrary mutations. Introspection, tracing, memory exhaustion, process
signal handling, hardware status flags, reference counts and every
private cache entry are outside the claim. Other runtimes may delegate.

## Conditional proof

Let each valid sample contribute its exact input word and each NaN
contribute positive zero in its original position. Count only valid
samples. NumPy reduces that sequence using pairwise summation and divides
by the count. The second pass subtracts the stored mean from each input,
zeros missing positions, squares and reduces with the same count.
For standard deviation the square root follows the stored variance.
For float32 both summations, the mean, centered values, products and
variance retain float32 precision. The count division uses a float64
quotient cast back to float32, matching the pinned NumPy promotion.

[Z3 checks](prove.py) prove the following statements in a model.

* Given equal prefixes and counts, each first-pass update leaves the
  same 32-bit or 64-bit sequence and count, starting from empty prefixes.
* Given the same stored center, keeping the first-pass zero on a missing
  lane equals resetting the centered value before squaring. The proof
  assumes square of positive zero is positive zero. Subtraction and
  squaring are otherwise arbitrary shared functions on words.
* Subtracting a batch origin preserves segment lengths and original
  positions. The eight-aligned recursive split shrinks both children.
* In real arithmetic, the permitted nonzero float32 centered magnitudes
  from 2⁻⁶³ to 2⁵⁶ have squares at least 2⁻¹²⁶ and at most 2¹¹². The
  bound on 4,096 such nonnegative terms is 2¹²⁴. Zero is separate.
  A nonzero quotient below the normal range delegates before conversion.

These statements imply equal reducer inputs under the stated assumptions.
They do not prove the correspondence between the model and compiled
machine instructions. Equal summation trees, count conversions, rounding,
square root, FFI behavior, memory ownership and Python side effects are
separate obligations. The tests below supply empirical evidence.

## Validation and remaining gaps

* The [numerical sweep](numeric.py) exercised 400 groups per precision
  through length 4,096, including 7/8/9 and 127/128/129 boundaries.
  Across 322,688 inputs, both statistics matched all 1,600 NumPy answers
  byte for byte. Removing missing slots first changed 350 results in this
  deliberately adversarial [bank](numeric.json).
* The table tests compare values, columns, metadata, layout, buffer
  ownership, pickle bytes, input state, warning categories and messages,
  exceptions and restoration. They include packed and repeated IDs,
  endian conversion, masks, user reduceat hooks and invalid segments.
* An [independent reconstruction](audit.py) reads Parquet row groups,
  checks list offsets, applies the quality cuts and builds matrices of
  equal-length light curves. NumPy reduces each matrix along its sample
  axis. [The audit](audit.json) checks every source against the later
  extension for both operations. The verifier also checks the standard
  deviations, selected rows, IDs and group boundaries against the
  [original timed build](METHOD.md). The host runs additionally compare
  output metadata and ECSV bytes against unmodified Astropy.
* The [Kepler replay](kepler.py) checks two statistics on all 17 files,
  with and without quality filtering. It compares bin times, widths, units,
  omission masks, data, data types, metadata and warning locations.
  The [unfiltered cases](kepler.json) reproduce 114 warnings per statistic
  across two columns. The [single-column clocks](BINNING.md) include
  the complete binning call. The time-bin revision added explicit replay
  for all-NaN segments. The original table policy still delegates.

The observations do not establish equivalence for all possible floating
inputs, physical validity of a variability threshold, or a population
frequency for either workflow.
