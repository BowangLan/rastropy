# Development206: borrowed-input mean preparation

A separate Rust prototype avoids the production default-mean kernel's N-sized
input and mask snapshots. It passed the finite numerical, failure, lifetime and
public-output checks described below. Its complete helper-component timings
regressed on clean and smaller inputs, and all twelve reference stability
screens failed. **It is not promoted to the production scope. The 100×/90%
goal remains unmet; 0/10 selected projects qualify.** The ten-project corpus is
an engineering selection, not an estimate of astronomers' workflow frequency.

## Implementation boundary

Current Main remains native SHA256
`96703fb2d5b7c6090db2e698e595550699109f3b915ca4858b58d744773f4062`.
It retains owned snapshots and its existing guards. This milestone changes no
production Rust implementation, installed binary, import routing or default.
The isolated borrowed binary is
`79fce97af82b8df56fc3c4e2be48918fd92160c2535b12ecbe711a5202108d79`,
2,281,192 bytes. Isolated public package wiring selects the actual new builtin
`default_nanmean_prepare_borrowed`; execution counters and per-call binding
checks distinguish selection and acceptance from merely installing a scope.

The new path holds the GIL and cooperative NumPy read leases throughout integer
classification and floating summation. It retains strong owners and exact
C-API byte views, copies only group starts, and allocates fresh NumPy-owned sums
and counts before summation. It does not store into input payloads. Every raw
word, including masked words, is classified before any scientific floating
addition. Unsupported words or noncanonical mask bytes decline before sums.
The supported dtype, row/group and legacy requested-buffer domain fences remain
unchanged. The Python public mask guard still makes bounded N-byte temporaries;
this is not a claim that the entire masked public path makes no snapshots.

Fresh private outputs now have NumPy `OWNDATA=True` and no base, unlike the
owned binding's Vec-backed output container. This is an intentional private
boundary difference, matching the genuine NumPy preparation control; the
public finishing arithmetic and original Astropy class reconstruction remain.

The original frozen prototype is source `d786b086…`. The actual v2 module is
`050c6d055794a85a101d82784c143931d3575d03004d1686add45fac1fd33e72`:
only the bootstrap module import/comment and corresponding crate visibility
were corrected after strict Clippy rejected loading the guard module twice.
Both release builds produced the identical isolated binary above. The seven
lease tests use a separate test-only libpython-linked harness. These revisions
are preserved separately rather than attributed to identical source bytes.

## Conditional correctness argument

The leaf mapping preserves row positions, maps admitted quiet NaNs and supplied
mask bytes to positive zero, and counts nonmissing values. The first element is
copied for singletons; other groups use first-plus-pairwise-tail, with NumPy's
eight-lane/block128 addition tree in the input precision. No widening, FMA or
reassociation is intended. Whole-source integer classification precedes sums,
so a late invalid raw word does not leave partial scientific arithmetic.

This is a source-level induction argument under the pinned NumPy addition
algorithm, matching floating controls/compiler behavior, valid initialized
storage extents, and stable input bytes. It is not a machine-checked proof of
the installed binary or of all Astropy behavior. Static disassembly review
finds no floating/vector instructions in this binary's preflight, the prefix
guard finishing before summation, and no input payload stores in the reviewed
leaves. Static instruction sites do not measure dynamic cost or prove causation.

Borrowed access requires **no out-of-band mutation and no incompatible live
Rust references or borrows during the entire extended read interval**. The GIL
and cooperative leases alone do not establish that premise. The lease registry
recognizes ordinary aliases sharing a terminal base key; separately constructed
opaque exporters can obscure a common allocation. Exact ndarray type does not
validate fabricated unsafe pointers. No racing-writer test could discharge
these storage and aliasing obligations. Unknown exporter routes are not certified.

## Executed correctness checks

| Check | Result and limit |
| --- | --- |
| Actual isolated binary, direct Python corpus | 121 passed; finite structural, dtype/endian, mask, failure, output ownership and numeric cases |
| Generated genuine NumPy word oracle | 4 tests passed, with mixed-exponent trials and unequal partitions in both precisions/endian orders |
| Fresh-process state corpus | 16 passed: exact, late-invalid decline, structural error and genuinely inexact sums across four dtypes |
| Rust algorithm/model suite | 133 passed: 124 existing and 9 new borrowed-model tests |
| Actual cooperative lease integration | Linked harness passed all 140 tests, including 7 new ownership/lease tests |
| Complete observed read/bin gates | Both unchanged Kepler cases passed A1/A2/candidate checks; 924 typed array references independently read back |
| 100k/1m/10m default-mean helper component matrix | All 504 saved outputs and 3,306 typed references independently checked, including actual selected binding and per-call reach |

The lease tests cover same-base exclusive reservations for values, masks and
starts; compatible shared readers; release on decline/error; overlapping
readonly views; fresh output ownership and source collection. Held write
reservations do not create mutable input slices and do not race scientific
reads. The test-only harness explicitly links the qualified CPython library;
its first unlinked attempt failed at link time before tests and is retained.

The complete observed gates retain the original 14,280-row file, its 14,242-row
quality-selected curve, all 25 input and 27 output columns, and original
20-row/default and 701-row/documented20min outputs. Reading and binning are both
inside these correctness recipes. They do not complete the selected Kepler-69
transit project or add a project vote.

## Default-mean helper component measurements

Each of twelve fixed cases retains one preflight, one warmup and twelve timed
calls per role: A1 and A2 are genuine unchanged Astropy controls; R is the
isolated borrowed pipeline scope. The measured call is the private helper
`downsample.reduceat(values, starts, downsample.nanmean_reduceat)`, including
its genuine class/mask/division tail; it is not a complete public
`aggregate_downsample` or TimeSeries workflow. R's constructor, entry, helper and exit are
inside the clock. Fixture construction is outside. No rows, groups or masks
were reduced in response to memory or timing results. The matrix contains
432 timed samples and 504 complete saved outputs.

All twelve A/A confidence intervals failed the predeclared requirement to lie
entirely within [0.95, 1.05]. Thus **none qualifies a speed claim**, including
cases with a large descriptive advantage. Wall medians in milliseconds are:

| Rows | Input | A1 | A2 | R |
| ---: | --- | ---: | ---: | ---: |
| 100,000 | f64 native clean | 0.329 | 0.316 | 3.327 |
| 100,000 | f64 big-endian NaNs | 0.629 | 0.634 | 3.804 |
| 100,000 | f32 native masked | 0.587 | 0.546 | 4.994 |
| 100,000 | f32 big-endian masked | 0.689 | 0.670 | 4.052 |
| 1,000,000 | f64 native clean | 2.011 | 2.024 | 8.995 |
| 1,000,000 | f64 big-endian NaNs | 36.166 | 42.548 | 11.581 |
| 1,000,000 | f32 native masked | 5.534 | 4.976 | 11.993 |
| 1,000,000 | f32 big-endian masked | 7.897 | 7.126 | 14.013 |
| 10,000,000 | f64 native clean | 28.822 | 25.443 | 63.113 |
| 10,000,000 | f64 big-endian NaNs | 446.702 | 502.169 | 69.774 |
| 10,000,000 | f32 native masked | 261.173 | 274.823 | 133.093 |
| 10,000,000 | f32 big-endian masked | 345.616 | 358.847 | 128.555 |

See the [exact compact statistics](results/component-summary206.json) and
[interactive descriptive view](descriptive-component-chart206.html). Process
and current-thread CPU diagnostics are retained separately from wall endpoints;
none replaces the failed wall-time qualification screen. Historical measurements
of another binary or another work boundary are not paired speed controls.

## Complete observed bin-operator measurements

Two further matrices retain all 84 outputs and 13,034 typed references from
the full observed curve, with 72 timed calls in total. These measure the bin
operator: FITS reading and curve preparation occur outside its clock. R includes
scope construction, entry and exit. This differs from the complete read/bin
correctness recipes above and is not a whole Kepler-69 workflow timing.

| Complete observed bin operator | A1 ms | A2 ms | R ms |
| --- | ---: | ---: | ---: |
| Default bins | 144.125 | 147.442 | 129.028 |
| Documented 20-minute bins | 182.534 | 204.121 | 121.510 |

Both original/original stability screens failed; these are descriptive medians,
with no qualified speed or coverage claim. The first completed measurement was
read back after correcting only a fresh terminal receipt; no scientific call
was repeated. See the [compact operator record](results/lightkurve-operator-summary206.json).

## Instrumented boundaries and next optimization

Four new fixed diagnostics retain 224 calls, 192 timed observations and 1,196
typed references, all independently read back. Twelve balanced rounds per case
include A1/A2 original helper calls, R with separately instrumented constructor,
entry, helper and exit, and P calling borrowed native preparation directly.
P returns a preparation tuple rather than a finished helper result, so it is a
distinct endpoint. The extra nested clock reads are inside these total clocks;
these observations are not substituted for the previous benchmark samples.

Median process CPU milliseconds for the R phases and distinct P preparation are:

| Input | Constructor | Entry | Helper | Exit | P preparation |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1m f64 clean | 1.098 | 1.435 | 5.232 | 0.083 | 4.982 |
| 1m f64 big-endian NaNs | 1.206 | 1.653 | 5.994 | 0.081 | 4.721 |
| 10m f64 clean | 1.159 | 1.450 | 44.877 | 0.086 | 43.401 |
| 10m f64 big-endian NaNs | 1.122 | 1.444 | 50.142 | 0.087 | 49.527 |

Phase medians are not additive, and different endpoints do not supply removable
time estimates, Amdahl projections or speed ratios. These observations support
investigating the native loops as well as fixed scope costs. Static review
finds runtime dtype/endian/missing-value decisions in mapped pairwise leaves;
a separately gated specialization is the next implementation hypothesis.
No current scalar borrowed path is promoted on this evidence. See the
[complete compact boundary record](results/boundary206/compact-summary.json).

## Guard-state diagnostic

A separate C witness captures qualified glibc FENV and actual errno immediately
around actual current-Main guard callbacks and controls. The wrapper defers its
own result serialization and exception handling until after capture; the
observed callbacks can allocate Python objects. It seeds nonzero x87 metadata and
`FE_INEXACT`, rotates four roles for 64 rounds across three actual scope owners,
and restores the original state after each observation.

Independent standard-library readback checked 768 rows and 2,304 complete image
references. All 192 guard, 192 restore and 192 identity observations matched.
Three of 192 yield-plus-identity observations, all under the pipeline owner,
changed opaque x87 metadata. Selected before/after captures retained flags, controls
and actual errno33. These finite scheduling-boundary observations do not
identify the cause of Main's retained strict byte22 failure, normalize its
images, waive it or establish complete state equivalence.

## Retained failures and proof status

The first strict Clippy attempt failed on duplicate-module loading; a separately
frozen source correction passed. The first embedded lease harness failed to
link CPython symbols; a separately frozen test-harness link correction passed.
The first Lightkurve operator report reader failed because the Root terminal
receipt omitted its required summary/result pin, after the scientific worker
had exited successfully. Reporting recovery preserves that original failure
and does not rerun the completed measurement.

Current Main's historical strict x87 metadata failure remains unresolved.
Output correctness in the finite corpus, selected state checks, ownership and
lease checks, source arguments and static binary review are distinct evidence.
Full arbitrary exporter/alias safety, post-arithmetic cleanup state, hidden
allocation/GC/reflection equivalence, all-domain failure/state parity and
population-level performance remain unproven. No release or project
qualification follows from this milestone.
