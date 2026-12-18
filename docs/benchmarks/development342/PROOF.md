# Quantity construction with output options

Reference implementations are [Astropy 7.2.4 Quantity.__new__](https://github.com/astropy/astropy/blob/v7.2.4/astropy/units/quantity.py#L410-L549)
and NumPy 2.5.5. The scope changes the path through `np.stack` in this
constructor. The [existing collection rules](../../quantity-collection.md)
also apply. An explicit request for radians is a conversion, even when
every input has the same unit.

## Admitted domain

* A built-in list or tuple of 2 through 2,000,000 exact Quantities with
  the same shape and native, aligned, C-contiguous float32 or float64
  buffers. Scalars qualify. No zero extent, rank above six or more than
  32 million elements in total. The only instance field must be the
  standard interned `_unit` key.
* The first unit determines the stacked representation. The shared-unit
  route accepts ordinary Astropy unit types. Mixed units need the existing
  built-in scale checks, range and rounding conditions in
  [the Python adapter](../../../src/rastropy/_quantity_scope.py).
  Arbitrary equivalencies between input rows go through Astropy.
* The new constructor route accepts positional or keyword values and
  output units, ordinary unit objects or strings, a keyword float dtype
  (`None`, `np.inexact`, `float`, `np.float32`, `np.float64`), order
  strings or None, integer ndmin and copy options with subok false.
  Unrecognized signatures, subclasses and unsupported options use the
  original constructor. Its inner stack can still use an eligible NumPy
  fast path. Invalid order, rank, dtype conversion and incompatible target
  errors are produced by NumPy or Astropy.
* Assume the normal constructors, unit registry, classes, shape and storage
  are stable throughout a call. No concurrent mutation, injected hooks,
  foreign object memory tricks, reentrant finalizers, allocation failure,
  profiling or tracing of intermediate operations. This is an explicit
  main-thread scope. The scope bindings are visible process-wide and
  restored at exit unless another caller replaces them.

## Conditional argument

1. Astropy resolves an explicit target before walking the input. A
   successful [Rust gather](../../../rust/src/quantity.rs) checks every
   item against the same exact Quantity class and common layout. Therefore
   the Python `all(isinstance(...))` test would be true. Exact types
   exclude per-row NumPy override dispatch. The previous Python loop
   established no additional property for this domain.
2. Let `w` be the checked product of the row dimensions, with scalar
   width one. For row `i` and element `j`, the destination offset
   `i*w + j` is inside the checked allocation. Disjoint row intervals
   partition the entire buffer. By induction the prefix through row
   `i` contains the same bits in stack order. For a shared unit this is
   a copy with no arithmetic. The width-one read preserves the sign of
   zero and NaN payload bits. The owner stays live, the GIL stays held
   and the destination is a new NumPy-owned buffer. A declined partial
   gather never returns its buffer.
3. With multiple input units, the existing adapter first scales to the
   first unit. Its correctness depends on ordinary Astropy multiplicative
   conversions, the dtype and the range checks. The explicit requested
   unit cannot generally replace that intermediate conversion. The
   two operations can round differently, especially for float32.
4. For admitted floating rows Astropy overrides the caller's copy option
   after stacking. It uses `copy=False` for the same unit and NumPy's
   copy-if-needed policy for a different target. The new path uses the
   same NumPy dtype, order, subok and ndmin operation, creates the second
   Quantity view, sets its source unit and calls Astropy's `to` when the
   target differs by identity. In particular, widening to float64 occurs
   before that last conversion. The same conversion and exception paths
   remain available, including enabled equivalencies on the result.

This argument establishes the index mapping and reduction to the same
operations under the stated premises. It relies on Python, NumPy, Astropy
and PyO3 contracts. No machine proof covers their implementations.

## Empirical checks and remaining gaps

* [Differential tests](../../../tests/test_quantity_collection.py)
  compare the entire NumPy base chain, flags, strides, unit identities,
  array bytes, exception types and messages, warnings, input immutability
  and restoration. They cover scalar and multidimensional rows, positional
  and keyword forms, negative zero, alternate precision, incompatible
  units, malformed late rows, custom dispatch and disabled contexts.
* The [upstream observer](upstream.py) ran every installed test module
  under `astropy.units.tests` in separate stock and scoped processes.
  [Ordered setup, call and teardown outcomes](upstream.json) matched.
  Each run had 3,823 passes, 23 skips and three expected failures. Both
  emitted a warning for the unregistered pytest slow marker. Only one
  upstream invocation used the new explicit-options path.
* The [benchmark checks](verify.py) require matching input and result
  hashes, shapes, flags, base class, warnings and ordered Galactic
  longitude and latitude bytes within each host. A separate
  [array calculation](reference.py) checks the IDs, degrees and radians
  against the complete columns. Only three individual input object
  states per timed visit are sampled. The hosted comparison cannot
  prove the astronomical validity of the original positions.
* The independent array control omits list construction. It answers a
  different performance question from combining objects already present
  in memory. The constructor clock is nested inside the catalog clock.
  The eight hosts use one survey shard and repeated prefixes. They add
  no population weights or independent project votes.

Unresolved cases include unusual unit registry side effects, exception
tracebacks, warning source locations, resource exhaustion, raw floating
environment metadata, unsupported runtime versions and arbitrary
subclasses. Tests and timings for the ordinary inputs do not establish
universal behavioral equivalence.
