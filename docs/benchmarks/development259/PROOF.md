# Stable numeric permutations and index construction

```python
import numpy as np
from astropy.table import Table
from rastropy import accelerate_column_sort, accelerate_index_lookup, capture_dispatch

visits = Table(
    {
        "id": np.repeat(np.arange(1024, dtype="i8")[::-1], 32),
        "mjd": np.linspace(60000.0, 60100.0, 32768),
    }
)
with capture_dispatch() as calls, accelerate_column_sort(), accelerate_index_lookup():
    visits.add_index("id")
    selected = visits.loc[np.arange(256, dtype="i8")]
    by_time = selected.argsort("mjd", kind="stable")
assert len(by_time) == 8192
print(calls)
```

The [NumPy argsort API](https://numpy.org/doc/stable/reference/generated/numpy.argsort.html)
preserves equal-key order for stable requests. Astropy uses a stable
permutation internally for a single-column [table index](https://docs.astropy.org/en/stable/table/indexing.html).
The new context works with the original Astropy classes. It intercepts
ordinary Column sorting, including the inner calls from `add_index`,
`Table.argsort` and `Table.sort`. The separate lookup context speeds up
batches of [integer requests](../development258/PROOF.md). It does not
accelerate the search by a floating-point index.

The local `rastropy.table.Table` and `QTable` also accelerate eligible
single-key ordering and first-index creation directly, without installing
a global hook. To avoid replacing the original Column class, direct calls
on a Column itself require the scope. `use_backend("astropy")` or the
environment variable `RASTROPY_DISABLE_ACCELERATION=1` delegates.

## Admission and observable behavior

* The fast path targets Astropy 7.2.4 and NumPy 2.4.6 or 2.5.5 on
  little-endian 64-bit machines with the native module and ordinary
  bindings. Use it synchronously on the main thread.
* Use `kind="stable"`, `kind="mergesort"` or `stable=True` on a plain
  Column. The wrapper accepts keyword arguments with axis 0 or −1,
  no field order and no conflicting options. Invalid, unspecified,
  positional, descending and unstable requests use the original method.
  Astropy's table-level `reverse=True` still reverses the permutation,
  including ties, just as its source does.
* The Column must be 1-D, C-contiguous, aligned and 4,096 to
  32,000,000 rows inclusive. Supported types are signed and unsigned
  integers through 64 bits and binary32 or binary64. Both byte orders
  are accepted. The Column must have no own indices, units, formatting,
  description, nonempty metadata or dtype metadata. Signaling NaNs
  delegate. Subclasses retain their method resolution. In particular,
  MaskedArray determines fill values and errors, and can then request a
  stable permutation of the filled ordinary Column.
* The scope installs a temporary descriptor on Column, visible through
  introspection. A class further down the inheritance chain can override
  ndarray sorting. The descriptor resumes method lookup after Column for
  subclasses. This matters for MaskedColumn, whose inheritance order puts
  Column ahead of MaskedArray. Scope exit removes the descriptor it owns,
  even after an exception, while preserving an external replacement.
* Local tables also require ordinary unindexed, unmasked Column storage
  without custom table or sort behavior. The local construction shortcut
  uses Astropy's Column constructor, gather, Table constructor and
  SortedArray, then supplies the engine instance to Astropy's original
  `add_index`. Astropy attaches the sliced index and handles subsequent
  row insertion, deletion, freezing and reloading. Explicit engines,
  existing indices and composite keys stay with Astropy.
* The native function holds the GIL, rejects overlapping input and output
  addresses and writes only to freshly allocated native int64 storage
  supplied by the adapter. Using `zeros_like` with the original Column
  template preserves NumPy ownership and invokes Column finalization.
  The result has no parent table. Metadata and layout are checked against
  actual reference outputs. No answer is cached across calls.

## Conditional proof

Assume ordinary immutable input for the duration of the operation, a
valid Astropy object graph, sufficient storage, unchanged NumPy and
Astropy bindings, and the normal floating-point environment.

1. **Ranks.** Safe widening preserves integer order. For uint64 flipping
   bit 63 before reading the bits as signed implements `x − 2⁶³` exactly.
   For an IEEE value, the exponent and fraction form a nonnegative
   magnitude rank. Integer negation reverses that order for negative
   numbers. Both zeros map to zero. Infinities bound all finite ranks.
   Quiet NaNs map to the same final rank above both infinities. The raw
   binary32 bits are sign-extended before extracting their 31 magnitude
   bits. No float comparison or arithmetic is required.
2. **Stable partition.** Start with row numbers in increasing order.
   The bitwise OR of each key XOR the first key identifies every varying
   bit. If it is zero all entries tie. Otherwise group by the next
   most significant eight bits, flipping the sign bit for signed order.
   More significant bits are constant, so every earlier bucket precedes
   every later one. Exclusive prefix sums give disjoint output ranges.
   A forward scatter preserves row order within each bucket. Its ending
   positions are the exact exclusive bucket endpoints.
3. **Termination and ties.** Each recursive call drops at least eight
   varying positions from the high end or finishes the low byte.
   There are at most eight levels. At most 16 remaining positions can
   instead be sorted by the pair (rank, source position). These pairs
   are unique. This gives the same result as stable sorting by rank.
   By induction the permutation is complete and ties are in original
   row order. The 32-million-row limit fits u32 positions and bounds
   two u32 work arrays to 256 MB combined. The input, rank conversion,
   output and higher-level Astropy allocations are additional.
4. **Runs.** On a nondecreasing sequence the identity is already the
   answer. For repeated values, optional sampling only decides whether
   to attempt a full comparison of adjacent ranks. Compression requires
   at most one run per eight rows. A stable sort of run numbers keeps
   separate equal runs in source order. Expanding each half-open span
   in ascending order therefore gives exactly the dense permutation.
   If compression declines, the complete input is sorted.
5. **Shared use.** Existing integer grouping also uses the new partitioner
   for 65,536 through 32 million keys with at least four varying bytes.
   The same permutation proof applies. Group boundaries and row gathering
   continue to use the existing implementations.

This proves the algorithm under stated assumptions. It does not prove
universal equivalence of Python descriptors, allocation failures,
monkeypatches, lazy metadata side effects, callbacks or floating-point
processor state. Transient introspection, traceback locations, foreign
writers and code executing concurrently in the same context are outside
the guarantee. The [earlier x87 observation](../development258/CHECKS.md)
remains unresolved. The [full-size checks](limits.py) exercise the
32-million-row boundary on selected signed integer patterns. Their
[digests](limits.json) document those four cases. Other types and
patterns at that size remain untested.

## Empirical checks

[Native tests](../../../rust/src/index_order.rs) enumerate all vectors
of length zero through eight over three extreme values, compare 65
varying-bit widths at seven lengths with a stable reference, and check
run recurrence and IEEE boundaries. [Python tests](../../../tests/test_column_sort.py)
exercise original and local classes, reverse views, metadata, layouts,
index attachment, subsequent mutations, rejected buffers, warnings,
errors, masks, cooperative multiple inheritance, contexts and restoration.

Run `uv run --locked --no-sync python -m pytest tests/test_column_sort.py`.
The [upstream replay](upstream.py) accepts `A` for stock or `C` for the new
scope, followed by an output path. On the locked 3.12 build the two
[ordered outcome digests](upstream.json) agreed. Each run passed 1,728
tests with one skipped QuadDtype case and 14 expected failures. The
outcome digest alone cannot establish native execution.

[The source scan](sites.py) over [ten releases](../development229/releases.json)
finds nine `add_index` and five explicitly stable sort call sites, including
NumPy calls and a fixture. [These matches](sites.json) are syntax candidates.
They establish neither receiver type nor frequency. To repeat, download
the listed source archives and pass their directory to `sites.py`.
