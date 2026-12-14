# Differential rotation of an SDO/AIA map

**The complete SunPy example took 18.27 seconds with the corrected
Rastropy wheel and 21.12 seconds with Astropy.** That is a 1.156× median
ratio, or 2.85 seconds saved, over 12 balanced rounds. The paired 95%
bootstrap interval was 1.008–1.255×. The measurements favor Rastropy
under the exploratory rule. The two identical reference roles had a
ratio of 1.036 with an interval of 0.918–1.080, outside the stricter
stability window. Peak resident memory for the combined workflow
process was 675.1 MiB.

All 39 warmup and measured results matched the checked science and
rendering snapshot. The corrected wrapper is opt-in. Use the
[corrected package](corrected/) for this result. In the [audit](AUDIT.json)
its results are under `corrected`. The top-level measurements retain the
initial package for comparison.

**The 100× target remains unmet.** This example is one of the ten
[public workflows](../../workflow-mix.md) selected from astronomy software,
papers and official documentation. Nine qualifying projects would satisfy
the engineering target. Zero currently qualify. A single solar observation
does not estimate the distribution of astronomers' work. The
[103-entry inventory](../../api-inventory.md) remains at 33 guarded, 18
partial and 52 reference entries. It excludes these two scoped methods
and provides no population estimate.

[Measurements](METRICS.md) · [Interactive comparison](timings.html) ·
[Audit](AUDIT.json) · [Proof and failures](PROOF.md) ·
[Reproduce](REPRODUCE.md) · [Use the scope](../../solar-geometry.md)

## What ran

The [SunPy gallery](https://docs.sunpy.org/en/stable/generated/gallery/differential_rotation/reprojected_map.html)
shows how to propagate an image to a later observer date. The
[pinned script](https://github.com/sunpy/sunpy/blob/b97a28db6e47fbc38369fb49b59162fb7e310aee/examples/differential_rotation/reprojected_map.py)
is retained with one extra trailing newline. The driver compiles all 28
top-level statements into separate code objects and executes them in order
in a shared namespace. No science expression or data selection was edited.
The original 512 MiB reference attempt stopped during statement 20.
This run used the available host memory and completed both reprojections
and figure draws.

The [sample](https://media.githubusercontent.com/media/sunpy/data/a10fdd852270aa6d8c990956bee34df532114836/sunpy/v1/AIA20110607_063302_0171_lowres.fits)
is a real 1024×1024 extreme-ultraviolet observation from 7 June 2011 at
171 Å. The output observer is on Earth five days later. Both versions
kept the helioprojective TAN WCS, observation times, array bytes including
NaN payloads, recorded metadata, seven warnings and the 640×480 and
1200×400 RGBA figures. The [verification record](PROOF.md) defines the
limits of this observation.

| Map | Type | Finite pixels | NaN pixels |
| --- | --- | ---: | ---: |
| Input | float32 | 1,048,576 | 0 |
| Solar surface propagation | float64 | 352,289 | 696,287 |
| Propagation with off-disk spherical screen | float64 | 542,925 | 505,651 |

The spherical screen added 190,636 finite pixels and lost none of the
originally finite ones in the first reprojection. This is an effect of
the two physical assumptions in the example. The two packages agree
on both results.

## Where the time goes

The [initial profile](raw/profile.log) showed 7.29 seconds inclusive in
Cartesian transforms and 2.24 seconds of self time in angle wrapping
during the reprojections. This motivated two operations that can run
without changing the client's public classes. The
[Python scope](../../../src/rastropy/_geometry.py) checks ordinary state
and layout. The [Rust code](../../../rust/src/geometry.rs) avoids assembling
an intermediate matrix of the input vectors and avoids the temporary
quotient array in single-turn wrapping.

In a correctness run, the candidate processed 55 rotations and 160 wraps
in Rust. It delegated 274 transforms and 356 wraps. [Observation of live
arrays](raw/shadow03/calls.jsonl) found 46,762,115 eligible vectors and
137,225,378 angles across the large calls. Another 28,057,269 vectors
used integer matrices, Distance components or both, with 11 calls in
each category. No interpolation, WCS projection or off-disk physics was
replaced.

A separate [instrumented replay](budget.py) measured the outermost calls
to the two operations and the WCS value conversions. Across three
reference executions, rotations and wrapping took 33.3–36.0% of the total.
The corresponding share for the initial candidate was 19.4–23.5%.
Assuming other work stays fixed, removing those methods entirely would
cap the speedup over the reference at approximately **1.50–1.56×**,
using 1/(1−fraction). The projection includes delegation within the
methods, so it is optimistic. A 100× result would require eliminating
at least 99% of the original time. The next investigation should measure
how much repeated frame conversion, coordinate construction and projection
can be safely shared between the forward and reverse mappings.

The [six raw profiles](raw/budget.jsonl) use local CPython monitoring
events. They exclude two formatting calls made after the timer on each
run. Monitoring perturbs execution. This diagnostic is separate from
the comparison and supplies no independent speed claim.

## Measurement design

| Workload | Time includes | Time excludes |
| --- | --- | --- |
| Full example | All script statements, local FITS decoding, dates, both contexts and reprojections, plotting, explicit Agg draws and scope entry and exit | Interpreter startup, dependency preloading, network transfer, compilation, forced collection before the clock, final snapshot and figure closure |
| Split and interleaved XYZ | A public transform and returned xyz storage, including per-call scope cost | Array extraction, read-only input setup and result hashing |
| Longitude | Public copy-and-wrap to 180°, including per-call scope cost | Angle setup and result hashing |
| Direct NumPy | Explicit ordered products and sums, or copied data and conditional additions and subtractions | Astropy classes, unit handling, scope and validation |

Three component sizes use the first suitable captured arrays. Medium takes
a 131,072-element prefix. Large retains all 1,048,576 entries. Super
concatenates four copies to reach 4,194,304. Only large represents an
unaltered complete captured array. The other two are derived stress
tests. These are counts of angles or three-component vectors. All nine
cases require equality with reference bytes. NumPy is an arithmetic
control on these inputs and omits scientific object handling.

Two roles execute identical original code. One uses the scoped package.
The workflow warms each role once and shuffles two copies of all six
possible orders using seed 20261228. Each of the 12 measured rounds has
three executions. All 39 outputs, including warmups, must have the
accepted digest. Dispatch tracing and per-statement checkpoints are
enabled separately during the gate. Timings include capturing warnings.
The one-process schedule measures warm execution.

The four component roles include the direct control. Each case uses
one shuffled warmup and 31, 21 or 15 measured rounds. A separate smoke
pass and a correctness pass precede collection. The 201 measured rounds
cover 804 timed calls. Every timed output is hashed outside its interval.
Reference and candidate layout, class and unit checks run before timing.
The verifier recomputes expected bits independently from captured inputs
and checks that the recorded runs finished in the intended order.

Medians use monotonic nanosecond clock pairs. Ratios divide the first
reference median by the candidate median. Each 95% interval uses 2,000
paired bootstrap draws over rounds. The exploratory faster screen requires
an interval above 1×, reference median drift at most 5%, and a median
effect larger than 5% and twice the reference drift. Slower reverses the
direction. Otherwise the comparison is inconclusive. Intervals are per
case and have no multiple-testing adjustment. The complete-workflow
record separately tests whether the entire reference ratio interval
falls inside 0.95–1.05. No lower confidence bound reaches 100×.

The host exposed three logical AMD EPYC CPUs. One CPU per process and
one numerical library thread were requested. The corrected gallery ran
on CPU 2 and components on CPU 1. The initial build used the reverse
allocation. Suites and diagnostics overlapped on the same host. Cache
effects, contention and process scheduling affect the results. Memory
figures use the process high-water resident set across all roles, including
setup. They cannot support a per-role memory claim.

## Component results and test status

Five of nine corrected comparisons passed the exploratory speed screen.
The largest accepted ratio, **2.92×** for 1,048,576 longitudes, corresponds
to roughly 27.7 ms versus 9.5 ms. The direct NumPy operation took about
57% of the candidate time there. It omits class and unit handling. The
interleaved large case and all three super cases had more than 5% drift
between reference medians. In particular, the 4.46× point estimate for
the super longitude case is inconclusive. The component worker peaked
at 360.2 MiB across all roles.

The corrected package passed 563 targeted cases and matched all five
upstream test modules in each role. Its [full test run](corrected/complete.log)
had 13,796 passes, 389 subtests passed and one failure in a separate
time-series floating-point state check. The failure recurred in an
[isolated run](corrected/isolated.log). See the [diagnostics and open
obligations](PROOF.md#failures-and-remaining-obligations).

## Build history

The initial wheel measured 19.665 s for Astropy and 16.312 s for Rastropy,
a 1.206× ratio with a paired interval of 1.036–1.316×. Its A/A interval of
0.893–1.109 exceeded the strict stability window. An additional limit
test later found duplicate warnings for exceptional inputs outside
the live solar data. The corrected wrapper rejects those scalars before
conversion. We ran the same full comparison again with that package.
The results remain separate. One corrected component attempt mislabeled
the CPU in its header. The [replication](corrected/replication.py)
reads actual affinity. All three component series are available, including
the mislabeled attempt. No case was selected for its speed.
