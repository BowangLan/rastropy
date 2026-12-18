# Separable medians inside L.A.Cosmic

[Rust](../../../rust/src/separable_median.rs) ·
[Scoped bindings](../../../src/rastropy/_separable_median.py) ·
[Public tests](../../../tests/test_ccdproc_lacosmic.py) ·
[Input contract](../../ccdproc-spatial.md#lacosmic)

## Assumptions and observable results

Use the unmodified packages in the [CCDProc lock](../development267/consumer/uv.lock)
on Linux x86-64, CPython 3.12 and ordinary NumPy allocation and comparison
semantics. The adapter pins SHA-256 hashes of the two Astro-SCRAPPY 1.3.0
extensions. Assume the C implementation in the installed wheel corresponds
to its included source. Require valid array storage and no concurrent
writes, binding changes during execution or allocation failures.

The two public functions, CCDProc's `cosmicray_lacosmic` and Astro-SCRAPPY's
`detect_cosmics`, execute their original code. The scope changes only the
detector module's private imports of `sepmedfilt5`, `sepmedfilt7` and
`sepmedfilt9`. Each supported filter returns a fresh writable, aligned,
C-contiguous float32 ndarray of the original shape and owns its data.
Other inputs return to the precise original filter with the same arguments.
The scope can import Astro-SCRAPPY and retains its loaded modules.

## Rank equivalence on the admitted domain

Let N be an odd filter width and r = (N − 1)/2. A supported pixel is a
finite normal binary32 value or positive zero. Integer classification
precedes comparisons. NaNs, infinities, subnormal values and negative
zero cause a decline. Equality on the remaining values implies identical
bits. Reordering equal values cannot affect output bytes.

For any threshold t, the test x ≥ t commutes with minimum and maximum if
the corresponding Boolean operations are AND and OR. Compare-exchange
uses precisely those two operations. A circuit that returns the majority
bit on all N-bit inputs therefore returns the middle order statistic
over the ordered pixel domain. A different answer could be separated
from the median by choosing the greater of the two answers as t.

* The Rust test `zero_one_principle` exhausts all 680 binary patterns
  across widths 3, 5, 7 and 9, including every tie configuration in
  that projection. The 3-pixel case also exercises a building block.
* [prove.py](prove.py) checks the installed C source hash and the
  comparison macros. It parses only the expected comparison statements
  and checks the same majority property for each reference network.
  As a separate empirical test it runs the compiled C and Rust filters
  on horizontal and vertical repetitions of every pattern.
* This proves the selection property of the comparison networks, given
  ordinary ordered comparisons. No proof of the compilers, wheel
  provenance or interpreter is implied.

## Image indexing

At an interior column x the horizontal windows contain exactly the N
columns x − r through x + r. Each ring slot stores results for all
interior columns of one row. After row y is inserted, slot y modulo N
holds its horizontal ranks. If the ring was full, only row y − N has
been overwritten. Induction gives exactly rows y − N + 1 through y
once the first N rows have been read. Their order in memory can rotate.
Rank is permutation invariant, so the vertical result goes to row y − r
at each interior column. The first and last completed rows are r and
height − r − 1. The remaining rows and outer r columns are copied from
the original image. Those columns need no horizontal scratch storage
because a vertical window never changes column.

Dimensions are at least N. The area bound of 2²⁴ limits all image
offsets. Scratch has N × (width − 2r) elements with width at most 65,536.
Rust checks alignment and contiguity before forming a slice and retains
the GIL. The AVX2 implementation compiles the same bounded loops with
the extra target feature after CPU detection. Rust tests compare both
paths with independent sorts over ring wraps and vector tails.

## Composition and evidence

Assume the remaining reference operations are deterministic with respect
to these array values and layouts. Replacing one admitted call preserves
its output and leaves the input unchanged. Induction over filter calls
then preserves the next input, branch decisions, number of iterations,
final mask and cleaned data under that assumption. Astro-SCRAPPY still
performs its own Laplacian, noise estimates, thresholding and repair.

The empirical checks include masked CCDData with uncertainty, bare arrays,
alternate cleaning and fine structure modes, invalid parameters, zero
iterations, disabled acceleration, other threads, missing context,
binding replacement and restoration. The checks compare bytes, layout,
units, metadata, warnings, exception types, messages and causes. The two
runs of Astro-SCRAPPY's own suite each had 25 passes and one expected
failure that passed (`test_median_clean`). The accelerated suite recorded
115 native filters. Its GMOS test uses the observation shipped in the wheel.
The [upstream runner](upstream.py) also executed CCDProc's 29 cosmic-ray
tests. All passed under both settings. The scope recorded 96 separable
medians in the accelerated run.

The [independent replay](local.json) records matching stock and accelerated
observations. All 62 guide entries matched on the same machine. Ten
downstream arrays differed between local and hosted stock. The complete
local result matched [reference profiles](../development284/reference.json)
101 and 111, and the hosted result matched 000 and 010. The two groups
differ in overscan and later results. No mixing of individual arrays
across profiles is allowed. Palomar comparisons include the complete
cleaned plane and mask. The [archive verifier](verify.py) also rejects
mutations of calls, bytes, routing, binary identity, clocks and schedules.

Object addresses, hidden state in extensions, profiler events, tracebacks,
out-of-memory errors, asynchronous exceptions and arbitrary concurrent
execution remain outside this argument. Digest comparisons assume no
collision. These observations establish no guarantee of the same timing
or complete object equivalence on other installations.
