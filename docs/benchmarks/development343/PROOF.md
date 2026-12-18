# Quantity iteration behavior and limits

References are Astropy 7.2.4
[iteration](https://github.com/astropy/astropy/blob/v7.2.4/astropy/units/quantity.py#L1250-L1257),
[view construction](https://github.com/astropy/astropy/blob/v7.2.4/astropy/units/quantity.py#L745-L842)
and [array finalization](https://github.com/astropy/astropy/blob/v7.2.4/astropy/units/quantity.py#L560-L583).
See the [Python adapter](../../../src/rastropy/_quantity_scope.py),
[Rust implementation](../../../rust/src/quantity.rs) and
[constructor obligations](../development342/PROOF.md).

## Supported state

The main-thread scope targets the original Quantity class on NumPy
2.5.5. An eligible source is a non-scalar exact Quantity with a canonical
native float32 or float64 descriptor and just an interned `_unit`
field. The unit at each step must be an ordinary Unit, PrefixUnit,
IrreducibleUnit or CompositeUnit. Zero-length axes, read-only inputs,
reversed rows, non-contiguous slices and repeated strides are allowed.
No Rust slice of the row data is taken. The separate collection operation
still has its own shape, layout and size bounds.

The program can change values, unit and metadata between advances.
We assume valid NumPy owners and lifetimes, and no concurrent mutation
or reentrant changes to the objects during a single step. Assume the
ordinary class methods, unit types and runtime contracts. Custom
descriptors, changes to class definitions, foreign pointers and raw
storage resizing underneath live views fall outside this argument.

## Conditional equivalence

1. Stock iteration rejects a scalar source before returning a Python
   map over `self.value`. Scalars and ineligible sources delegate.
   The accelerated branch also obtains one value view and one built-in
   map at iterator creation. Nothing is prefetched. After k successful
   calls to next, both have advanced the same underlying NumPy iterator
   k times. If view construction raises after fetching an element, map
   has consumed exactly that element. The next call therefore resumes
   at the same position. Exhaustion uses the same map implementation.
2. A non-scalar yielded item is an exact ndarray. For that input the
   reference array normalization with no requested cast or order and
   copy-if-needed returns the same object. For a NumPy scalar both
   paths instead call NumPy to build a separate zero-dimensional array.
   The fast branch calls NumPy's PyArray_View with the same dtype and
   exact Quantity type. NumPy establishes the owner, offset, shape,
   strides and flags. No arithmetic or remapping is performed in Rust.
3. In the reference, the first finalizer sees an exact ndarray. Setting
   an ordinary UnitBase stores the object itself. On the second
   finalization the new view already has a non-null unit, so there is
   no unit or metadata to copy. The fast branch therefore sets the
   same field directly after the first finalizer. It checks the live
   dictionary and unit type at every step. An added info attribute,
   missing field or unusual unit uses the original bound view logic,
   including its failures. Previously yielded objects keep their own
   units. Shared row storage remains shared and scalar storage separate.
4. The environment switch is sampled at iterator creation. Per-step
   checks include the original scope identity, context variable,
   thread, selected backend and relevant class bindings. An iterator
   used outside its owning scope resumes via Astropy. The original
   constructor, iterator and NumPy dispatch bindings are restored on
   exit. A foreign replacement is preserved and reported. Pickling the
   map uses the bound method name and restores Astropy's view builder.

This argument reduces the admitted transitions to the reference
operations under Python, NumPy, Astropy and PyO3 contracts. It does
not constitute a machine-checked proof of those dependencies.

## Empirical checks

* [Differential tests](../../../tests/test_quantity_iteration.py) cover
  shapes, live changes, stale iterators, cross-thread consumption, unit
  errors, storage aliasing, warning messages, read-only propagation,
  nonfinite bit patterns and all available pickle protocols. Generated
  action sequences compare output bytes, base chains and failures after
  each operation. After unpickling, units can be distinct even between
  two stock runs. Compare which objects share each unit within a run
  and compare the pickle bytes between runs. [Buffer checks](../../../tests/test_native_buffers.py)
  also include an unaligned view.
* The [upstream observer](../development342/upstream.py) found the same
  ordered setup, call and teardown results in separate processes.
  [Both runs](upstream.json) had 3,823 passes, 23 skips and three
  expected failures, plus an unregistered slow-marker warning. The
  scoped run yielded 61 native elements in these tests.
* [Hosted validation](verify.py) checks 240 visits. Each list visit
  verifies the type, unit, layout, backing owner and ordered digest of
  every yielded pair. Across warmup and measurement, stock, repeat,
  prior and current account for 66,989,760 row observations, including
  repeated visits to the same objects in the archive. The independent
  [array calculation](../development342/reference.py) checks input IDs,
  degree and radian hashes. Galactic outputs must match within a host.
  The eight hosts use a single survey shard.

## Open obligations

Method and class binding identity under reflection, profiling events,
allocation failures, traceback or warning source locations, changes
to the environment switch after iterator creation, and floating-point
status registers are outside the claim. The wrapper is process-visible
while installed. Unsupported subclasses and metadata use Astropy.
Matching sampled executions does not establish parity for every possible
operation sequence or the prevalence of this workflow.
