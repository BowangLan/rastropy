# What the detector evidence establishes

## Reference and contract

The oracle is Astropy 7.2.4 on NumPy 2.5.5, CPython 3.12.16, Linux x86-64.
The [API notes](../../image-blocks.md) define the dispatch boundaries.
Use well-formed, addressable buffers, stable bindings, normal memory
availability, the default rounding and exception environment and no
concurrent mutations. The wrapper retains the original NDData decorator
and validates plain integer factors with Astropy. Unsupported calls invoke
the undecorated reference body inside that decorator. A user callback must
execute exactly as often as in the reference. A speculative native result
must never change input bytes or escape when declined.

For supported calls we seek equality of type, dtype, unit, shape, element
bits including signed zero, strides, ownership and writeability, absence of
input aliasing, input and container state, warning category and text in
order, and exception class and message. The scope must restore owned module
bindings after success or failure and preserve an external replacement.
Callable identity of the two replacements and module identity of the two
local namespaces intentionally differ. Source locations, allocation
addresses, profiler events, private dispatch telemetry and elapsed time
are outside that equality relation.

## Proven model properties

[prove.py](prove.py) checks selected source expressions and solves the
following integer and bit-vector problems. [MODEL.json](MODEL.json)
records 15 unsatisfiable counterexample searches and nine satisfiable
negative controls using Z3 4.15.4.

* For a positive axis length `L = q b + r` with `q ≥ 1`, `b ≥ 1` and
  `0 ≤ r < b`, each complete cell coordinate `k b + i` lies in the
  trimmed prefix. Distinct valid pairs cannot collide. The last offset
  and transition to the next cell are exact. By Euclidean division every
  prefix index has such a pair. No dropped index belongs to a full cell.
  Applying the result independently on each axis yields the Cartesian
  partition. With `r = 0` the same formula labels all replicas.
* A signed or unsigned 8, 16, 32 or 64-bit pixel extended to 64 bits
  contributes to a sum modulo 2⁶⁴. For all quadruples the two row and
  column orders in the model give identical bits. Dropping a term and
  shifting a cell by one both admit counterexamples.
* Up to 2²⁰ integer magnitudes below 2³² have sum below 2⁵². By the
  triangle inequality this bounds every partial sum. Each integer value
  in this range is exact in binary64, so moving that conversion after
  the sum preserves the mathematical numerator. Wider means use
  floating-point inputs to the reduction.

These theorems apply to the stated models. The source checks cannot
establish refinement from all Rust loops, NumPy iterators, PyO3 borrows,
the compiler or host arithmetic to those models. No theorem covers
floating addition order, rounding after division or public exceptions.

## Empirical evidence

| Question | Check | Limit |
| --- | --- | --- |
| Are every small pair and mask pattern represented? | [Packed tests](enumerate_blocks.py) cover all 65,536 byte pairs in both integer interpretations, all 16-bit Boolean patterns as planes and cubes, all missing masks over the fixed values 1 through 16 and six reductions per array. Replication covers every 16-bit signed and unsigned input and every finite binary16 encoding promoted to binary32. | 36 packed calls, 33 native. All NaN masks share one call per operation. Ordinary sum and mean decline for nonfinite totals, and nanmean declines for the empty cell. Contexts and storage layouts are fixed. |
| Can real layouts change results? | [Seeded comparison](edges.py) checks bytes, dtype, flags and strides across 3,000 layouts and six functions. The wheel matched all 18,000, with 16,512 native and 1,488 delegated. | Samples include trimmed and coalesced rows, opposite byte orders and wide integer means. They do not exhaust shape, value and stride combinations. |
| Are container and failure semantics preserved? | [Python tests](../../../tests/test_blocks.py) compare invalid calls, callback side effects, malformed factors, mask and uncertainty arrays, units, metadata, read-only inputs, warnings and scope restoration. [Rust tests](../../../rust/src/blocks.rs) check small cubes, overflow, trimming and nonfinite decisions. | No universal proof for arbitrary subclasses, descriptors, third-party wrappers or numerical libraries. |
| Do the observations match independent pixel arithmetic? | [Verifier](verify.py) reads FITS cards and big-endian integers directly, applies BZERO, checks raw header and input hashes, gathers each cell offset separately, and reconstructs sums, means, masks and replicated outputs. The integer-valued float fixtures sum exactly before division. | The Photutils mesh is an observed input to the independent replication check. Fitting and rejection are compared against the client implementation. They are not independently derived. |
| Can stored results hide a bad comparison? | [36 negative tests](test_verify.py) reject changes to sample order, intervals, memory provenance, controls, blobs, flags, shape, input hashes, votes, CCD metadata, warnings and dispatch. | Saved arrays preserve values. Live strides and ownership are producer observations. Logs cannot prove a faithful clock or honest producer. |

The upstream comparisons use unchanged original classes. Scope activation
is observed through dispatch counters. Passing a reference-only test proves
nothing about native execution. The CCDProc checks require new, disjoint
data, equal independent headers, ADU units and no new mask, WCS or
uncertainty. Photutils checks both meshes, the cropped view, the set of
instance attributes and prepared input snapshots. Timing excludes those
checks. For the generic harness, full comparisons precede timing. For the
downstream runs, output and warning checks repeat after every timed call.

## Failures and remaining obligations

Early development exposed 47 numerical differences and 328 layout failures
in two different exploratory sweeps. The final wrapper delegates buffered
single trimmed floating blocks and long contiguous runs. It handles a
nonstandard singleton stride explicitly. An overly broad guard initially
declined eligible coalesced rows. A test helper also tried to serialize
a Quantity through its disabled method. The corrected helper observes the
underlying ndarray and unit separately. See [early results](raw/compare.log),
[stride cases](raw/edges.log) and [wheel rerun](raw/edges-wheel.log).
The initial packed-domain script assumed that every delegation emits a
warning. The corrected assertion directly checks nonfinite totals too.

The first project test pass found two stale import expectations and one
fixture setup error in a time-series guard test. The import checks now name
both spellings of the local NDData namespace and the single changed
Photutils import, preserving the threshold for the other targets. An
isolated run lost x87 history during setup on another case. The updated
fixture allows up to eight attempts to obtain a genuine nonzero input
before testing. Every guard and its input and output checks still run
once per scheduled invocation. This change addresses setup only. It
cannot guarantee host preservation of x87 history during a call.
[Initial](tests.tar.gz) and [retested](retested.tar.gz) tests are retained.

Open obligations include all floating-point cancellation and subnormal
patterns, signaling NaNs, unusual NumPy builds, allocator failures, hostile
mutation of shared modules, effective memory limits for large temporaries,
and arbitrary thread or task interleavings. The scope is observable through
module attribute identity. A previously imported alias can bypass it.
Performance on the selected images supplies no population estimate.
