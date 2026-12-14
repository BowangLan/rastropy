# What matches the reference

**The structural lemmas have machine-checked proofs under their listed
assumptions. The complete implementation has differential evidence.**
In particular, the entire set of floating-point inputs has not been
exhaustively checked. The [solver](proof.py), [integration tests](../../../tests/test_grouped_sigma.py),
[edge cases](stress.py) and [observed transitions](transitions.py) answer
different questions.

## Contract

Compare with the original [Astropy 7.2.4 group methods](https://github.com/astropy/astropy/blob/v7.2.4/astropy/table/groups.py)
calling [sigma_clipped_stats](https://github.com/astropy/astropy/blob/v7.2.4/astropy/stats/sigma_clipping.py)
on each group, axis None, median center, population standard deviation,
three sigma on both sides, five iterations, no mask value, mask or growth.
The result for one column is a Column with a row per group and three
entries per row in mean, median, standard deviation order. Table keys
are taken from the first row of each group. Non-key columns are reduced
individually in their original order. Unsupported inputs use the
reference, including its warnings, column omissions and exception chains.

The [public admission rules](../../grouped-statistics.md#sigma-clipped-statistics)
restrict this to ordinary one-dimensional columns in a complete partition,
unchanged functions, ordinary metadata, standard error policy, NumPy 2.5.5
without alternate NaN reducers, Astropy 7.2.4 and qualified Linux x86-64
rounding controls. Input sizes are bounded before scratch allocation in
the native routine. Private callers must provide aligned contiguous typed
vectors and native signed index boundaries. A malformed partition raises
ValueError. Valid unsupported buffers can return None. Direct private
buffer failures differ from public fallback behavior.

For local tables, an equivalent local parent type and the existing local
group class are intentional. The explicit [original-class scope](../../accelerate-tables.md)
changes selected method objects across the process until exit. It is
owned by the main thread and uses a context variable. Original bound
aliases, out-of-context calls and background threads retain their
original behavior. Traceback frames, warning locations, method identity
and introspection are observably different. Scoped installation and
restoration are part of the tests.

## Conditional equivalence argument

1. **Partition.** Write b for the boundary vector and n for a group
   size. The validated endpoints are zero and the column length, and
   successive boundaries increase strictly. Thus the half-open row
   slices are nonempty, disjoint, ordered and cover the column. A copied
   slice starts in the original order. Integer inputs through 32 bits
   widen exactly to binary64, including the unsigned maximum. The scalar
   reference uses binary64 for their summaries and comparisons. No
   integer value passes through binary32.
2. **Median.** In the nonempty slice, the two middle zero-based ranks
   are floor((n−1)/2) and floor(n/2). The Rust selection primitive
   supplies the upper one with the lesser partition to its left.
   For even n the maximum of that partition is the lower rank, including
   ties. For odd n only the selected value contributes. Finite inputs
   make the only numerically equal, bit-distinct values the two zeros.
   The positive zero outer sum normalizes a selected negative zero.
   This argument assumes the standard library's partition contract.
3. **Rounded arithmetic.** The reference [NaN functions](https://github.com/numpy/numpy/blob/afcbc6d21a88a7b59c5bfe115198e24ed51b3dae/numpy/lib/_nanfunctions_impl.py)
   have no missing samples to replace in this domain. The Rust
   [binary64](../../../rust/src/lib.rs) and [binary32](../../../rust/src/grouped_f32.rs)
   sums use the contiguous NumPy reduction order. They reduce short
   slices sequentially, use eight lanes up to 128 entries, then split
   recursively on multiples of eight. The final count division uses
   binary64 followed by conversion to the working type. Subtraction of
   the stored mean, squares, variance storage, square root and bound
   arithmetic use the working precision. This correspondence assumes
   the locked NumPy iterator and [summation implementation](https://github.com/numpy/numpy/blob/afcbc6d21a88a7b59c5bfe115198e24ed51b3dae/numpy/_core/src/umath/loops_utils.h.src),
   round-to-nearest ties-to-even, gradual underflow, no fused multiply-add
   or reassociation, and equivalent division and square root rounding.
   There is no epsilon or tolerance in the clipping decision.
4. **Transition.** Given equal ordered input bits and identical rounded
   operations, both paths compute identical lower and upper limits.
   The closed predicate keeps ties. A forward stable compaction writes
   each survivor at the number of preceding survivors, never overwriting
   an unread value. This is the same subsequence as the reference's
   Boolean indexing. Induction gives equal retained bits and counts at
   each pass. If the count stays constant, no item changed and the current
   summary can be reused. Otherwise, repeat for at most five passes.
   If the fifth pass drops an observation, summarize the new survivors
   without a sixth rejection. A hypothetical empty intermediate result
   delegates the whole column before a partial output can be published.
5. **State.** The [adapter](../../../src/rastropy/table/grouped.py)
   requests the original column's group cache at the normal stage,
   creates an independent output, applies name, unit, format, description
   and metadata, then uses the parent constructor. The public scope
   retains the original Table and Column classes. Skipped per-group
   slicing can omit arbitrary user hooks, so custom column types,
   nonstandard metadata and callbacks delegate. Equality of all possible
   Python object graphs is an open obligation.

### Arithmetic envelope

Let q be −43 for binary32 and −418 for binary64. Every admitted finite
value is a multiple of 2^q, including signed zeros. Adding such values
with the assumed rounding still yields multiples of 2^q. Where the
representable grid is finer, the exact multiple is representable. Where
it is coarser, the rounded grid is nested. A nonzero sum therefore has
magnitude at least 2^q. A nonzero mean is at least 2^(q−12) because
the count is at most 4096. For a zero sample this bounds its nonzero
deviation. For nonzero samples the closest distinct rounded mean is
at least the spacing immediately below the minimum admitted magnitude,
which exceeds the same lower bound. Therefore nonzero squares are at
least 2^(2(q−12)). Positive accumulation and one further division give
a nonzero variance floor of 2^(2(q−12)−12), inside the normal range.
The upper powers 48 and 433 bound sample magnitudes. A mean below
twice that envelope allows deviations below four times the envelope.
Even a sum of 4096 such squares, with a further bit of headroom,
is within the corresponding maximum power. The factor-of-two margins
assume ordinary relative rounding error over the bounded sum tree.
These are mathematical range arguments, not proofs of compiler output.

## Executable evidence

* [19 solver checks](raw/proof.json) rule out counterexamples to local
  rank, indexing, closed-interval, compaction, termination, fifth-pass,
  signed-zero and conditional exponent statements. Each has satisfiable
  preconditions. The solver models a summary as a deterministic function
  of an ordered population. It does not translate the production Rust,
  model the NumPy iterator or certify the compiler.
* [Rust tests](../../../rust/src/grouped_clip.rs) include the sample
  0 through n−1 for every n from 1 through 4,096, symmetric boundary
  ties, reuse after negative zero and a cascade with a late rejection.
  The [differential suite](../../../tests/test_grouped_sigma.py)
  compares actual callback outcomes and separately instruments
  SigmaClip bounds. It checks metadata, base storage, cache fields,
  subsequent mutation, warnings as errors, exception causes,
  restoration, thread and context behavior, default and alias drift,
  invalid partitions and unsupported callbacks.
* [Stress results](raw/stress.json) compare every ordered word of
  length 1–6 over −1, −0, +0, +1 in each precision. Additional
  adversarial and seeded groups bring the total to 13,552 groups.
  Repeated eight-value groups test the simultaneous 32-million-row and
  four-million-group limits. These last checks compute the reference
  on one repeated group and compare each output. They test all three
  over-limit combinations without timing extrapolation.
* The [independent reader](transitions.py) uses Arrow batches, checks
  all list offsets, and uses a cumulative count difference. The timing
  program uses row groups and reduceat. They agree on IDs, multiplicities
  and all magnitude bytes. For 47,319 groups, 125,029 recorded triples
  of lower bound, upper bound and count agreed with instrumented
  SigmaClip. Reapplying every Rust bound in Python gave identical
  final retained values. The trace describes membership implicitly,
  without exposing intermediate private Rust buffers. There were
  955 groups with a rejection on pass five. The standalone reference
  and both wheel routes also matched all three final statistics.
* A [119-sample counterexample](raw/counterexample.json) from ZTF DR24
  records a tie at the fourth upper bound. On this object an axis-wise
  alternative excludes an extra observation and changes the standard
  deviation enough to change a hypothetical 0.05 mag decision.
  [Eight offline checks](test_observed.py) cover it and six adjacent
  inputs. The first test harness attempted to access a private
  extension before importing it. The [first log](raw/before-explicit-import.log)
  and [corrected run](raw/observed.log) are retained.

## Remaining gaps

No general proof covers equivalence of every floating-point operand,
all observable process state or arbitrary third-party changes. Assumptions
include immutable library bindings after ordinary imports, original AST
and numeric environment, stable valid arrays and metadata, no concurrent
writers and sufficient memory. Missing packages, tracing and audit hooks,
arbitrary mutation, asynchronous exceptions, floating-point sticky flags,
allocation order and resource exhaustion are outside the claim.
Neither the controlled tests nor the benchmark establish equivalence
of every Astropy workflow or speed coverage of the astronomy population.
