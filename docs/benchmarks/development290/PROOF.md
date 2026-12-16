# What parallel projection preserves

[Admission](../../../src/rastropy/wcs/_mapping.py) · [Partitions](../../../src/rastropy/wcs/_grid.py)
· [Parameters](../../../src/rastropy/wcs/_reuse.py) · [Rust](../../../rust/src/geometry.rs)
· [Tests](../../../tests/test_pixel_mappings.py)

## Contract

Start with the [single-worker contract](../development286/PROOF.md)
including its numerical and version assumptions. Require an ordinary
two-axis undistorted TAN or SIN WCS pair, matching ICRS or FK5 J2000
frames and two dense binary64 input arrays of the same shape. All
existing model, graph, unit, transformation, coordinate and runtime
guards still apply. The public scope takes `workers=None` or an exact
integer 1 to 8. Invalid values including `True` and NumPy integers
raise `ValueError` before installing bindings. Direct imports and the
CLI use the default of at most four tasks.

The parallel path begins at 262,144 positions. Take the minimum of
the requested limit, the number of logical CPUs in the calling
thread's affinity and the integer quotient of positions by 131,072.
A single task, missing affinity support or an OS error querying it
uses the original serial path. Below 65,536 or above 16,777,216 the
tiled projection declines. The optional cache retains its own admission
rules. A cache hit avoids both serial and parallel projection.

## Mechanically checked results

[Z3](prove.py) checks 21 statements for task counts 2 through 8.
Every premise set must have a witness and the negated conclusion must
be unsatisfiable. Let `B = 32768`, `N` be the number of positions,
`K = ceil(N / B)` and `w` the assigned count. For `4Bw ≤ N ≤ 2²⁴`,
slice endpoint `i` is `min(N, B floor(i K / w))`.

* Starts are tile-aligned. Slices cover the full array, each has at
  least four tiles' worth of rows and each final byte offset fits in
  28 bits for an interleaved pair of binary64 values.
* An arbitrary valid row belongs to exactly one half-open slice.
  Together with the [within-tile obligations](../development286/prove.py)
  this gives one writer per row for successful tasks. A tail of one
  row is allowed.
* For Boolean task results one rejection is sufficient to reject
  the whole calculation. The proof concerns the logical predicate.
  Thread termination, exceptions and memory safety require separate
  arguments.

These results concern a mathematical model. No formal verification of
the Python interpreter, compiled Rust, WCSLIB, ERFA or libm is claimed.

## Conditional equivalence

1. Initialize the original WCS models and each private `Wcsprm` copy
   before starting workers. Compare the admitted header, flags and
   binary numerical parameters. Copy only the low-level state so
   arbitrary Python attributes cannot invoke a deep-copy hook.
   Assume the library copies independent native storage and this
   parameter description covers all active state. The current
   [WCSLIB thread guidance](https://www.atnf.csiro.au/computing/software/wcs/wcslib/threads.html)
   requires setup before concurrent transformations. The pinned
   Astropy build uses WCSLIB 8.4. The guidance alone cannot verify
   that build.
2. The stock [forward pipeline](https://github.com/astropy/astropy/blob/v7.2.4/astropy/wcs/src/astropy_wcs.c#L252-L285)
   has no admitted distortion to apply. The private
   [forward transform](https://github.com/astropy/astropy/blob/v7.2.4/astropy/wcs/src/wcslib_wrap.c#L1651-L1688)
   uses the same WCSLIB projection and origin. The
   [inverse](https://github.com/astropy/astropy/blob/v7.2.4/astropy/wcs/src/wcslib_wrap.c#L1850-L1880)
   also uses the same initialized projection. The wrappers release
   Python's interpreter lock for these operations. Each task has its
   own two structs, scratch array and output slice. The caller's
   arrays are only read. No other code may change inputs, helper
   bindings, WCS configuration, frames or floating-point controls
   during a call.
3. The FK5 conversion copies a tile to owned Rust storage before
   releasing the interpreter lock. The same rotation function and
   numerical order apply. Each worker checks floating-point controls.
   Assume equivalent per-row transforms across batch sizes and
   identical trigonometric results. Preserve forward pixels before the
   reverse call can adjust their origin in place. Reproject still
   checks both residuals and declines the whole calculation on an
   invalid result or a residual exceeding one pixel.
4. The executor context joins outstanding tasks even on early refusal.
   A rejected copy, rejected tile or caught worker error discards
   all candidate output. The original operation determines the public
   answer, warnings or exception. A correct fallback answer remains
   eligible for ordinary caching. Only successful projections
   increment `projected` and contribute to `parallel` or
   `max_partitions`. These count selected work, independent of how
   many threads the OS actually runs at once.
5. After joining, the original high-level operation checks 17 positions
   and exercises lazy state. Valid answers use read-only strided views
   over an owned writable base. Existing [cache ownership and lifetime
   rules](../development285/PROOF.md) still apply. The sampled check
   can miss errors at unexamined positions.

## Empirical evidence and gaps

The [seeded campaign](qualify.py) compared every output byte at
[18,712,350 positions](domain.json) in 36 cases. Each case used stock
Astropy, the direct import, and three scope configurations. The checks
cover layout, base mutation, input snapshots, selected WCS attributes,
headers, warning absence and binding restoration. On three eligible CPUs
the default dispatched 3 serial, 9 two-task and 24 three-task calls.
Requesting eight respected that cap. The unit tests separately simulate
CPU availability and run real transformations with up to eight tasks.
They exercise a barrier between threads, distinct native objects,
partial writes, invalid final pixels, startup failure, rejection,
recovery, caller mutation and cache invalidation. CI also runs the
[three upper-bound comparisons](../development286/qualify.py).

The [upstream replay](upstream.json) tests public module integration.
Its six unmodified files yielded 532 passes and 141 skips, with 138
tests deselected. Test outcomes and 25 warning observations matched
the [stock record](../development285/tests-stock.json). All 3,514
mapping calls delegated. This replay contributes no direct evidence
for parallel numerical equality. The [M17 measurements](REPORT.md)
compare the complete observed science and plotting records in the
[specified experiment](METHOD.md). Digest checks assume SHA-256 collision
resistance.

Universal equivalence remains open. Distinct builds, vector math,
unobserved lazy state, custom hooks, warning registries, traceback
locations, floating-point status flags, resource exhaustion and
concurrent mutation are outside this argument. Model initialization
errors may propagate during inspection. The tests cannot exclude
a scheduling-dependent bug or hidden native alias.
