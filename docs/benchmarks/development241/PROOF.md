# Grouped MAD · contract and verification

## What is equivalent under the stated assumptions

Fix the ordinary default calls
`grouped.groups.aggregate(median_absolute_deviation)` and
`grouped.groups.aggregate(mad_std)` on an eligible table.
The Python callback may be imported from `astropy.stats` or
`rastropy.stats`. The [public contract](../../grouped-statistics.md#robust-scatter)
describes the Python dispatch routes. The numerical oracle is the installed
Astropy 7.2.4 `stats/funcs.py` and NumPy 2.5.5. See the
[Astropy table guide](https://docs.astropy.org/en/stable/table/operations.html)
and [definition of robust sigma](https://docs.astropy.org/en/stable/api/astropy.stats.mad_std.html).

The result must contain one row per existing group, with keys taken
from the first row of each group, and preserve column order, names,
units, format, description, metadata, dtypes, masks where present and
the input's public table class. The local classes remain subclasses.
The original-class context keeps original Astropy objects. The retained
comparisons check the separate source table, its groups and lazy state
as well as the new table, errors, warning categories and messages.
They do not guarantee equal Python traceback locations or object IDs.

### Preconditions

* Use a canonical grouped Table or QTable, 128 or more groups, 1–4,096
  rows each and a strictly increasing signed integer partition from
  zero through the row count. Keys, metadata, arbitrary callbacks and
  mixed payloads follow the [segmented reducer contract](../../grouped-statistics.md).
  The optimized payload is exactly a one-dimensional unmasked ordinary
  Column, float32 or float64, with no dtype metadata. MaskedColumn,
  Quantity, integer and nonfinite payloads follow Astropy. A separate
  eligible column can still use Rust.
* Use fixed standard library bindings and the original function defaults.
  The adapter verifies the identities, code objects and default tuples
  of the two reference functions and, when applicable, the selected local
  wrapper. A custom `reduceat` on those functions disqualifies them.
  It rejects partials and wrappers. Treat imports before initialization,
  live module globals, custom behavior in descriptors, unit classes and
  interventions via tracing or monkeypatching as assumptions beyond
  the checked bindings. The checks do not authenticate an adversarial
  interpreter.
* Hold the objects and their backing memory stable. Use a supported
  x86-64 Linux build with nearest-even rounding, gradual underflow,
  masked floating-point exceptions, default NumPy error settings and
  buffer size 8,192. Assume valid array descriptors, adequate memory
  and ordinary allocations. Admitted nonzero float32 magnitudes are
  in [2⁻⁶³, 2⁵⁰], and float64 magnitudes in [10⁻¹⁰⁰, 10¹⁰⁰].
  Both zero signs are admitted. Assumptions about the runtime include
  correct IEEE operations without unsafe reassociation and the current
  NumPy scalar coercion policy.

## Argument for the numerical kernel

For sorted input `x` of length `n`, the zero-based central indices are
`(n−1)//2` and `n//2`. An odd-length median returns one central value.
For even length, NumPy adds the two selected values at input precision,
then divides by two. The reduction uses a positive zero identity.
The [float32](../../../rust/src/grouped_f32.rs) and
[float64](../../../rust/src/grouped.rs) kernels reuse the existing
median functions. They select the upper rank by in-place partition
and take the maximum below the partition for the lower rank on even
groups. This argument relies on the Rust standard library's partition
contract. A permutation inside the owned buffer preserves the multiset
of absolute deviations from a fixed center. The residuals are computed
in the original precision, after the first median is rounded. Selecting
the median of those residuals therefore uses the same central values
as sorting a fresh array. The ordering of signed zeros may differ
internally. The positive summation identity and absolute value remove
the sign distinction on the returned MAD.

For binary32, the accepted inputs lie on a grid of step 2⁻⁸⁶.
Their smallest allowed nonzero binade starts at 2⁻⁶³ and there are
23 fraction bits. For binary64 use the conservative binade 2⁻³³³
and 52 fraction bits, giving step 2⁻³⁸⁵. Adding or subtracting grid
multiples stays on that grid after correctly rounded operations.
Where floating-point spacing is finer, the mathematical grid point
is exactly representable. Where spacing is coarser the steps are
integer multiples of the grid spacing. Dividing a rounded pair sum
by two can halve the grid step. Two medians can therefore refine
the initial grid by at most two powers of two. The smallest possible
nonzero pre-scale output is bounded below by 2⁻⁸⁸ or 2⁻³⁸⁷.
The upper operand bounds of 2⁵⁰ and 2³³³ permit the two middle
values to sum, the residuals to reach twice the input bound and
their central pair to sum without overflow. These ceilings are
powers of two and exactly representable. Division by one or two
is exact at these exponents. Widening *only* the float32 sum's
division to binary64 cannot alter that division.

The default `mad_std` callback multiplies the completed MAD by
`1.482602218505602`. The [adapter](../../../src/rastropy/table/grouped.py)
uses the same Python scalar on the resulting array. Equality with
individual NumPy scalars assumes the same weak-scalar conversion
and correctly rounded multiplication at each precision. A product
of zero is positive zero. Other products remain far from the limits
of these formats. Numeric rejection discards the entire column
before reference fallback. Both Rust functions own copies of the
partition and values before releasing the GIL. Neither permutes the
caller's array.

## Machine-checked local facts

[The solver script](proof.py) requires satisfiable premises and
an unsatisfiable counterexample for every obligation.
[Z3 4.15.4 returned 20 unsatisfiable results](raw/proof.json).

| Queries | What they check |
|---:|---|
| 4 | Middle ranks and the equivalent sorted-oracle formulas, including odd and even lengths |
| 2 | Index bounds within a segment and coverage of adjoining windows |
| 3 | Pivot rank, preceding maximum rank and rank uniqueness under count premises |
| 1 | Invariance of the residual count below a threshold under a swap |
| 2 | Average and residual bounds in real arithmetic |
| 2 | Normal exponents under the stated grid and upper bounds |
| 2 | The binary64 and nearest-even binary32 scale encodings |
| 4 | Positive zero from the mixed-zero sum and absolute value of negative zero in each precision |

These are local lemmas. The argument connecting the code to the rank
premises, the grid induction, the complete floating-point operation
sequence, library selection algorithms, compiler output, state
changes and warning behavior have no end-to-end machine proof.

## Empirical checks

* [128 dedicated tests](../../../tests/test_grouped_mad.py) compare both
  callbacks from both packages across four table classes, two precisions,
  ordinary and reversed byte order, adjacent values, zero signs, ties,
  read-only storage, the 127/128-group boundary, 4,096/4,097-row boundary,
  masks, NaN, infinity, magnitudes outside the domain, mixed columns,
  unrecognized callbacks, changed dependencies, warning-as-error and
  malformed buffers. Comparisons include independent inputs, source
  storage, metadata, caches, output edits and wrappers restored on exit.
  The original-class test also compares the pickle representation.
* [The installed-wheel sweep](stress.py) enumerates 335,922 ordered
  sequences per precision. These are **all** lengths 1–7 over
  `−3, −0, +0, 1, nextafter(1,+∞), 9`. It checks bit patterns against
  full sorting and Astropy axis reductions, with input preservation.
  Additionally the public grouping context handles one sample of each
  length 1–4,096, covering 8,390,656 observations per precision, drawn
  from powers of two, neighbors, signs, endpoints and signed zeros.
  Each size compares both public callbacks to the original Astropy loop.
  [The record](raw/stress.json) identifies the native binary and byte
  digests. Larger multisets, permutations and mantissas are sampled.
* [The ZTF check](oracle.py) reads Arrow batches separately from the
  timed worker. It validates list lengths against `nepochs`, uses Arrow's
  validity predicates and parent indices, counts by parent, sorts by
  parent and magnitude, selects the central ranks, repeats on residuals
  and sorts surviving IDs. It imports neither astronomy package. Both
  paths still use PyArrow and NumPy. [All three results](raw/oracle.json)
  agree with the [unmodified reference](raw/reference.jsonl), including
  the complete score and selected ID arrays. Byte comparisons via SHA-256
  assume collision resistance. The [equal-length alternative](experiment.py)
  is checked only on its scientific outputs and input arrays. It has no
  corresponding long table, group cache or parent metadata to compare.

## Failures and open limits

[An early private-buffer test](raw/private-buffer.log) assumed both
precision helpers raised ValueError on a noncontiguous private argument.
The existing float64 path uses PyO3's TypeError. Tests now require
the exact type per helper. The initial [focused run](raw/old-routes.log)
passed its equality and serialization comparisons and failed two old
dispatch checks that required delegation of `mad_std`. I stopped
[the concurrent full run](raw/interrupted.log) at that point. The
only changed test file before the [first completed run](raw/before-reload/tests.json)
was `test_table_scope_aggregate.py`. The final tests require native routing
on eligible ordinary columns and continued fallback on Quantity columns.
The interrupted run contributes no passing or timing evidence.

The [first completed run](raw/before-reload/complete.log) found two
dispatch failures after a separate test reloaded `rastropy.stats`.
The older implementation captured the identities of all four functions
together. A reload replaced the local wrappers and unintentionally
disabled both original callbacks. The [five-test reproduction](raw/reload-repro.log)
preserved correct results but missed both required dispatches. The
updated guards check the reference functions independently. The local
module refreshes its own snapshots on reload. Old aliases delegate.
The [new regression](raw/reload-fixed.log) checks both packages and the
stale alias. The two wheels differ in Python source. The Rust binary
is identical. Only the final wheel entered the measurement protocol.

This study does not establish a fast route for standalone column-group
methods, arbitrary user functions, mask-aware MAD or nondefault axes.
Direct class identity across the local and reference imports, all
possible callback side effects and CPU status metadata outside the
numerical contract remain unresolved. The [previous time study](../development240/PROOF.md#limits-on-state-parity)
also records an independent intermittent x87 metadata issue.

## Exception cleanup state

The [full project run](raw/complete.log) on the corrected wheel recorded
**one failure**. In [the time-series test](../../../tests/test_guard_ambient.py)
line 298, the first different byte of the native state key was offset 22.
The actual byte was zero and the expected byte was 0x10. This is in the
x87 instruction history. The assertion checks the state after an injected
exception through a copy of the cleanup logic with the genuine restoration
function. The test had preserved the primary exception at the preceding
assertion. It does not call the grouped MAD path.

[Isolated runs](raw/ambient.log) of all 19 tests from that module passed
on both wheels. The [additional diagnostic](cleanup.py) called the same
test with the same fixture 128 times on each build. Each iteration was
recorded once. A failed assertion ends that sample.

| Wheel | Passed | First unsuccessful assertion |
|---|---:|---|
| [Previous](raw/cleanup240.json) | 127 | Sample 105, line 298, after cleanup |
| [Current](raw/cleanup241.json) | 127 | Sample 101, line 53, during setup |

Indices start at zero. The previous wheel's saved keys differ at offsets
22–26 and 28–33, all within the history region. The current wheel's
additional failure occurred between loading a prepared state and
checking a fresh capture, before invoking the code under test. It did
not record individual bytes at that earlier assertion. These diagnostic
observations are separate from the failed full run. They demonstrate
that related failures can occur on the preceding build and in setup.
They neither identify the cause of the full-run mismatch nor prove
that the restoration code is correct. See also the [earlier controls
outside Python](../development239/PROOF.md#open-failure-in-the-time-series-guard).

The source and tests are unchanged since the failing run. A clean-suite
launch condition stopped the initial timing request before any timing
worker ran. After identifying the scope of the failure, we ran the
separate grouped-table experiment with its predeclared checks unchanged.
The standard audit preserves the failure. The strict clean-suite check
rejects this build.
