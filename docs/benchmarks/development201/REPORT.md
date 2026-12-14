# Development 201: public downsampling gap and index acceleration

Development 201 extends the guarded public downsampling path with native gap-mask
construction and index relabeling. Three complete comparison cases passed the
selected A1/A2/R output and state observations. Both 1-million-row candidates
completed under the fixed resource limit, with complete saved outputs but no
reference-parity or speed claim. The overall 100×/90% target remains unmet; the
fixed ten-project mix has no new qualified project vote.

All four fixed timing runs completed and passed complete-output readback, but
every original/original stability screen failed. Their ratios remain descriptive
and inconclusive. No sample was removed, corrected, replaced or retried.

## What changed

The original positive-gap loop scans all N relative timestamps for each of G
detected gaps. The replacement keeps original two-part Time operations and their
resulting longdouble arrays. Genuine NumPy searchsorted computes the exact open
interval endpoints, using right insertion at each gap end and left insertion at
the next bin start. Rust clears the union of the resulting integer ranges.
The Rust union is O(N+G); validation, bin-edge arrays B and NumPy searches make
the full replacement O(N+B+G log N), replacing the original gap loop's O(NG).
No longdouble-to-float64 conversion, tolerance or nominal-contiguity shortcut is
used. The observed 100k fixture had 1,452 positive gap comparisons that removed
zero rows; those exact comparisons were retained rather than assumed away.

For a large ordinary indexed gather, original SlicedIndex constructs a Python
coordinate list, Index constructs a dictionary and SortedArray constructs a new
row-number list. The native replacement validates a full row-label permutation
and a unique, nonempty, in-range gather, builds a dense inverse and scans labels
in existing key order. Both versions are O(N+K) in the ordinary average-case
mapping model; this change reduces Python object allocation and interpreter
work. It keeps the actual SlicedIndex, Index and SortedArray objects, original
key-data slicing, Time precision and subsequent query/write implementations.
Sliced key data is assigned before a fresh owning public row-number array, as in
the reference. Empty/duplicate/unadmitted gathers delegate to the whole original
method rather than changing dictionary or empty-dtype behavior.

The public entry authenticates the pinned [Astropy 7.2.4 implementation](https://github.com/astropy/astropy/blob/v7.2.4/astropy/timeseries/downsample.py)
and substitutes only its gap-loop AST statement. The other 30 statement ASTs
and locations are checked unchanged. Every admitted call receives fresh
function/globals/helper/count objects. Original sorting, time/bin construction,
relative-time arithmetic, grouping and output construction remain. The index
scope temporarily owns only SlicedIndex.replace_rows and restores it afterward.
This structural correspondence is evidence, not a whole-function equivalence
proof. Original imports using only accelerate_downsampling() still accelerate
the reduction helper alone; public facade reach is tested separately.

Default aggregate_func=None is eligible for gap/index acceleration while retaining
genuine Astropy nanmean_reduceat and entering no explicit reduction scope.
Supported explicit callbacks can compose the existing reduction scope. This does
not establish a default Lightkurve workflow speedup or reach through all original
third-party imports.

## Source boundary and checks

The final working-tree native is
`b3b9e3f4ccc964e806738fab16e6b40c51e787ce256daa6e93d9fbea33cce0f2`
(2,156,976 bytes), with Rastropy 0.13.0 and the pinned Astropy 7.2.4 / NumPy 2.5.5
runtime. The final facade, gap entry and index scope are bound in the whole-v2
admissions; the inherited reducer scope is
`71a34b5e00cbc179f815ec839444a12cbc2c770746eecc1901f84a8b97ec629c`.
These are working-tree builds, not a new wheel or release acceptance.

The final Python cohort passed **399 tests**, with zero failures/errors/skips.
The benchmark harness cohort passed **22 tests**. Corrected strict Clippy passed.
The final release Rust suite passed **109 tests** with one test thread after
the type-alias/div_ceil lint correction. The preceding 59d8b976… run also passed
109 tests and remains separate evidence. Build/Rust checks used their separately declared resource
budget; they are not public science workers under the 384 MiB limit.

All whole-v2 roles used fresh processes, matched original-first imports, the
actual Main public facade for R, CPU1, one native/BLAS thread, 384 MiB owned-tree
RSS, 300 seconds and no automatic retry. All 11 role terminals closed with exit
zero, unchanged source/runtime/input pins and an empty owned process tree.
No scientific rows/columns were removed to fit the gate.

## Complete retained correctness observations

| Case | Input → output | Roles | Independent result | Typed array references |
| --- | --- | --- | --- | ---: |
| Observed Kepler, 20-minute explicit median | 14,280 rows / 20 columns → 701 / 21 | A1, A2, R | Selected A/A then A/R passed | 207 |
| Generated 100k, explicit median | 100,000 / 4 → 10,000 / 5 | A1, A2, R | Selected A/A then A/R passed | 60 |
| Generated 100k, default mean | 100,000 / 4 → 10,000 / 5 | A1, A2, R | New default-mean A/A then A/R passed | 60 |
| Generated 1m, explicit median | 1,000,000 / 4 → 100,000 / 5 | R only | Complete candidate bytes; no reference parity | 20 |
| Generated 1m, default mean | 1,000,000 / 4 → 100,000 / 5 | R only | Complete candidate bytes; no reference parity | 20 |

The independent stdlib readers checked every retained NPY header and complete
payload, **367 array references** in total, plus selected serialized descriptors.
All new A/A/R comparisons retain their full modern descriptors. The older
Kepler gold lacks exactly five fields: masked, and the first Time column's
shape, ndim, location and writeable. V2 projects only those five fields for the
legacy-gold cross-check and explicitly records that older oracle's coverage gap.
No projection is applied to the new A/A/R comparison and no broad intersection
of fields is used. Generated median also checks the closed development200 gold;
the default case has its own new default-mean reference roles.

Both 1m candidate outputs and their historical median input bytes were read
back. Candidate median sampled peak RSS was **301,703,168 bytes**; default mean
was **293,916,672 bytes**. These are whole role-process observations, not timed
operator intervals. Development200's original 1m median exceeded the fixed cap
before completing its output (403,943,424 sampled bytes). That refused run and
its partial result remain evidence; it supplies no output oracle or speed
baseline. It also does not establish that original default mean would refuse.

Native reach is based on actual counters, not installation:

| R case | Gap blocks / rows / gaps | Index accepts / row labels / gathered rows | Explicit reduction accepts / rows / groups |
| --- | --- | --- | --- |
| Kepler median | 1 / 14,280 / 96 | 2 / 28,560 / 28,560 | 19 / 271,320 / 13,319 |
| 100k median | 1 / 100,000 / 1,452 | 2 / 200,000 / 200,000 | 3 / 300,000 / 30,000 |
| 100k default | 1 / 100,000 / 1,452 | 2 / 200,000 / 200,000 | No explicit reduction scope |
| 1m median, R only | 1 / 1,000,000 / 14,724 | 2 / 2,000,000 / 2,000,000 | 3 / 3,000,000 / 300,000 |
| 1m default, R only | 1 / 1,000,000 / 14,724 | 2 / 2,000,000 / 2,000,000 | No explicit reduction scope |

Each index case records one ordinary Column gather and one ndarray gather, with
no index or gap fallback. Kepler retains all 19 reducer fields, including four
original first all-NaN groups and 2,800 remaining exactly suppressed all-NaN
median groups; 19 fields are packed internally. Generated medians retain the
integer-Column first-group replay and one internal pack. Default mean uses its
original optimized reducer. Warnings, helper restoration and selected input
state passed their declared role checks. These live facts remain reviewed
producer observations linked to closed custody receipts.

## Four retained complete timing results

Four new CLI matrices were admitted independently of the unchanged development200
samples. Their fixed protocol includes all 42 calls, twelve ordered paired
rounds, unchanged A/A and 100× screens, complete outputs and no outlier removal,
retiming or replacement of an unfavorable matrix. Local CLI publication_qualified
remains false; ratio qualification and population/project coverage are separate.

| Complete measured boundary | A1/R point ratio and 95% interval | A/A 95% interval | Interpretation |
| --- | --- | --- | --- |
| Kepler median operator | 23.17× (16.49–25.11×) | 0.90906–1.06333 | inconclusive_AA |
| Kepler read + median operator | 4.17× (3.41–4.50×) | 0.84217–1.00193 | inconclusive_AA |
| Generated100k median public operation | 65.44× (51.99–75.93×) | 0.93305–1.10275 | inconclusive_AA |
| Generated100k default-mean public operation | 26.51× (23.58–29.23×) | 0.87305–1.03653 | inconclusive_AA |

These four source-bound local engineering runs retain all **168 outputs**,
**144 timed samples** and **2,828 typed array references**. Independent readers
recompute the full schedule, every saved output and all 2,000 exact-rational
bootstrap resamples per case. The entire A/A interval must fit [0.95,1.05]; all
four fail. No controlled speed effect or 100× claim follows from the large point
ratios. Diagnostics are retained without attributing a cause or adjusting data.
The standalone [comparison view](comparison.html) labels these limits.

## Failed attempts remain failed evidence

The archive retains each attempt, controller receipt, raw result and source
variant. Selected successes from a failed cohort are not a whole-cohort pass.

| Closed phase or cohort | Actual outcome |
| --- | --- |
| First original profile setup | Exit1; wrong slice_indices owner in instrumentation; corrected profile02 passed |
| Initial native/public 194-test cohort | **145 passed, 49 failed**; retained before bool-admission correction |
| Bool-corrected 194-test cohort | **193 passed, 1 failed**; reference indexed-write/query assumption remained |
| First revised one-case write-reference check | **1 failed**, including Original remove_indices behavior |
| Second revised one-case write-reference check | **1 passed**; finite selected total194 across closed cohorts, not a retroactive whole pass |
| First whole-entry 182-test cohort | **175 passed, 7 failed** |
| Info-adjusted whole-entry 182-test cohort | **175 passed, 7 failed**; retained info/serialization guard variants |
| Selected serialization follow-up | **35 passed** |
| First strict Clippy | Exit101; corrected lint phase passed |
| First complete whole gate | Exit1 before its first public call; legacy gold descriptor mismatch |
| Final QA / harness cohorts | **399 passed / 22 passed**, respectively |

Callback guards also retain the diagnosed ordering counterexample: native rows
were computed before original key-data slicing, while Original constructs them
afterward. Relevant instance/class slicing callbacks and replaced Time-format
registrations now decline before native computation; regression tests compare
actual final engine state and literal callback sequences. No index is discarded.
Earlier bool, dtype-metadata, reference-assumption and schema failures are not
collapsed into one purported successful run. Development200's resource refusal,
five timing matrices and four packed-mean counterexamples/fallback restrictions
remain unchanged.

## Proof boundaries and publication

For admitted finite sorted times, insertion endpoints describe the same strict
open gap membership; interval-union induction and the dense inverse mapping give
explicit integer arguments. Exhaustive small cases, finite differential tests
and these complete workflows validate selected outputs and state empirically.
They do not prove universal behavioral equivalence. Source/AST identity is
structural evidence; immutable unmodified transitive runtime, valid allocations
and stable input buffers remain assumptions.

Native element-payload bounds are 128 MiB, separate from Python/NumPy metadata,
caller buffers, original key-data copies and process RSS. Gap snapshots finish
before detach; index borrows remain under the GIL. Source/binding, ordinary dtype,
Time-format, metadata, thread/context, backend, warning and hardware-control
admission is intentionally limited. Unsupported calls use the declared original
paths. Native allocation and guard observations can precede fallback, so full
MemoryError timing, FENV/errno, hidden caches, temporary graphs, allocation/GC/
refcount, signals/traps, arbitrary foreign mutation and reflection parity remain
unproved. Saved bytes cannot independently recover live class/ownership or
execution facts.

No 90% population denominator, new whole-project qualification, universal 100×
claim, new wheel or full-suite/release acceptance follows.

[MANIFEST.json](MANIFEST.json) pins the immutable [evidence archive](evidence.tar.gz).
The archive preserves raw results, all closed process/controller receipts,
failed source variants, final Main/native/test/benchmark bodies and source/runtime
locators. Full-byte content addressing deduplicates equal bodies without altering
NPY, JSON or source bytes. The preceding development200 archive and manifest are
pinned unchanged. [verification.json](verification.json) records independent
CAS/NPY/status checks and offline whole-output/statistics recomputation.
[VERIFY.md](VERIFY.md) supplies the standalone stdlib command.

Cryptographic collision resistance and trust in the archived reviewed stdlib
readers are explicit assumptions. Verification does not recreate historical
execution, live class/ownership facts or sampled hardware/process observations.
