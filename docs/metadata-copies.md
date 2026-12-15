# Copying table and image metadata

[Astropy Table.copy](https://docs.astropy.org/en/stable/api/astropy.table.Table.html)
duplicates column data and nested metadata by default. For large provenance
records, the Python traversal of a list or tuple can dominate the copy.

```python
import numpy as np
from astropy.table import Table
import rastropy

spectrum = Table({"counts": np.arange(32)})
spectrum.meta["exposure_ids"] = list(range(10_000))
with rastropy.accelerate_metadata_copies() as scope:
    trial = spectrum.copy()
trial.meta["exposure_ids"].pop()
assert len(spectrum.meta["exposure_ids"]) == 10_000
print(scope.snapshot())
```

For an existing script, use `uv run python -m rastropy --scope metadata-copies --audit script.py`.
The scope temporarily replaces the imported `deepcopy` functions used by
Astropy's Table, Column, table operations, MetaData descriptor and NDData
modules. It leaves the `copy` module and its global registry untouched.
Only one-argument calls on exact nonempty dictionaries enter Rust.
The scope counts dictionaries, including small ones, and delegates
non-dictionary roots directly. Nested leaves can still use Python.

For `rastropy.table.Table` and `QTable`, ordinary `copy()` calls with
at least 128 top-level metadata keys or a top-level list, tuple or
dictionary of at least 128 entries can use Rust automatically.
The local path supplies a private request to the original constructor so
metadata is copied after the columns. The request returns a regular
dictionary and never enters the metadata memo. Grouped inputs, custom
classes and shallow copies use the inherited method. A shallow copy still
shares column storage and nested metadata. Avoid relying on small objects
getting faster. For numerical data in metadata, a NumPy array can already
be efficient with stock Astropy.

## What is guaranteed conditionally

The [Rust traversal](../rust/src/metadata_copy.rs) implements the ordinary
container cases of [Python deep copying](https://docs.python.org/3.12/library/copy.html).
The [route checks](../src/rastropy/_metadata_copy.py) require GIL-enabled
CPython 3.11–3.13, Astropy 7.2.4, recognized dispatch bindings and enabled
acceleration. Use a fresh scope on the main thread in one synchronous
context. The imported function identities change process-wide. Other
threads and unrelated contexts call the original. A context inherited on
the same thread can use the fast path until exit. On exit, restore each
owned binding and preserve any competing edit. Such an edit raises on
normal exit. On exceptional exit the caller's exception takes precedence.

The following argument assumes the standard copy implementation and
handlers, stable registries, standard Python identity keys, enough memory
and recursion depth, no concurrent mutation, tracing or asynchronous
interruptions. Assume custom copy methods obey the usual memo protocol.
It addresses graph structure and observable values up to fresh allocations.

1. An initially private, empty memo has no substitution for an atomic
   leaf. Exact strings, bytes, integers, floats, booleans and None copy
   to themselves. Until an external handler runs, only mutable containers
   and tuples that changed can acquire mappings. Their live identity keys
   are distinct from those of the leaves. Therefore an all-atomic tuple
   may be returned as is and an all-atomic list may be sliced in bulk.
   No child invokes a handler or adds a memo entry. Retain the list in
   the same order as the ordinary element loop.
2. Otherwise follow the shared memo, including a prior mapping to None.
   Register the empty copy of each new list or dictionary before its
   children. Every back edge then finds the corresponding in-progress
   object. For a dictionary, copy the value before its key, in insertion
   order. A tuple becomes a new tuple exactly when a copied child changes
   identity, unless a path through a mutable child already memoized it.
   In that case use the earlier result. Retain completed non-identity
   copies via the standard keep-alive helper.
3. Send all other types, including subclasses, Quantity, ndarray and
   user-defined objects, to the original copier with the same memo. Also
   delegate at native depth 24. After the first delegation, even atomic
   leaves require a memo lookup. Thus replacement entries introduced by
   a callback are respected. Under the assumptions above, induction over
   the finite traversal gives the same ordered graph and alias relations.
   Errors propagate immediately with the same preceding memo writes.

## Machine-checked obligations

The [solver model](benchmarks/development276/prove.py) covers the private
atomic sequence branch under the assumptions above. A single arbitrary
64-bit atomic identity is absent from an empty memo. Writing a distinct
mutable container, changed tuple or keep-alive key preserves that fact.
Composing those steps covers any finite sequence of these writes. For
an all-atomic list, writing the output mapping twice gives the same
final mapping as writing it once. The key order argument also relies
on Python retaining insertion order when replacing an existing value
and on there being no intervening child writes.

The other induction uses an arbitrary integer position in an output
prefix. Starting with an empty prefix, appending an unchanged identity
preserves agreement at that position. At the end all positions agree
with the source, including repeats. The tuple change flag stays false.
This assumes the standard handlers for the six atom types and the usual
indexing, slicing and allocation semantics. Z3 verifies formulas about
the model. It does not execute PyO3 or verify the compiler. A separate
bit-vector proof checks both halves of the packed photon ID for every
pair of unsigned 32-bit inputs. The measurement worker checks those
bounds and round trips on the actual source.

## Evidence and gaps

The [finite graph test](../tests/test_metadata_graphs.py) enumerates
12,728 constructions. An ordered root dictionary points to two labeled
vertices, each a list, dictionary or tuple, with at most one tuple.
Each has zero to two ordered edges to either vertex, the root, a fixed
atom, an atomic list or an atomic tuple. A tuple cannot point directly
to itself. This gives 43 choices per mutable vertex and 31 per tuple.
The test compares an identity-preserving correspondence of the resulting
graphs, original-object reuse, dictionary order, final memo mappings,
memo key order and keep-alive order against Python. This finite comparison
is empirical and covers only those constructions.

[Tests](../tests/test_metadata_copy.py) exercise seeded memos, a tuple
cycle, shared descendants, depth boundaries, custom reducers, exceptions,
warnings, source mutation, QTable and group state, coordinates, WCS and
restoration. The [benchmark protocol](benchmarks/development276/METHOD.md)
separates a downstream analysis from constructed provenance workloads.
These checks are empirical. No exhaustive equivalence proof covers
CPython internals, PyO3, arbitrary copy hooks, recursion limits, stack
inspection, exact tracebacks, allocation counts, warning locations,
container capacity as reported by `__sizeof__`, or callback-driven
changes to interpreter registries. The two entry
points differ in class identity and temporarily visible module bindings.
