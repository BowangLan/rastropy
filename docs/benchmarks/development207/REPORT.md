# Development207: specialized borrowed mean preparation

This separate Rust prototype selects precision, byte order and missing-value
handling before its inner loops. It retains development206's complete integer
preflight, exact first-plus-pairwise-tail addition tree, cooperative read leases,
held GIL, prebuilt NumPy outputs and resource domain. Current production Main is
unchanged. **The 100×/90% goal remains unmet; 0/10 selected projects qualify.**
The ten-project corpus is an engineering selection, not a population estimate.

## Exact source and binary boundaries

| Role | SHA256 |
| --- | --- |
| Current Main native | `96703fb2d5b7c6090db2e698e595550699109f3b915ca4858b58d744773f4062` |
| Previous isolated borrowed native | `79fce97af82b8df56fc3c4e2be48918fd92160c2535b12ecbe711a5202108d79` |
| New isolated native, 2,295,416 bytes | `570cb21ad23aa127a03974dc9ce980b9bd02c2770e65a51305c8b6ffdc838eac` |
| New module source | `67aed134be2b7a96da551e72085f5c375567df4310aa7b69f50f708a37d7dcfe` |
| Frozen core | `8076a6295b27c84b2b06f4f67527b7361fc35668881faf2cd5aea295642fe132` |

The copied candidate's 43 Python bodies are identical to development206,
including its explicit borrowed selector. No scope-cost cache proposal is
included. Neither prototype is installed into Main or selected by its current
default. The private native API name is unchanged.

Complete preflight dispatches by precision, byte order and mask presence using
integer operations. Only successful preflight chooses a missing or clean sum
route. A supplied all-false mask can select clean leaves while its real read
lease remains held; mask presence and class reconstruction semantics are not
collapsed. Hidden invalid values still decline before any scientific sum.
Clean leaves omit NaN and mask tests; swapped leaves use a fixed integer byte
swap. Every sum retains the same leaf order, precision, singleton copy and
pairwise joins.

## Executed correctness and retained failures

The new binary passed **153 direct Python cases**, including 32 new genuine
NumPy/analytic cases; **four generated mixed-exponent oracle tests**; and
**16 fresh-process state cases**. It passed **136 Rust tests**, comprising 124
existing tests and 12 borrowed-model tests, plus strict release Clippy. These
136 do not include development206's separate seven embedded lease tests.
Independent standard-library readback checked the saved test counts, identities,
phase closure and retained failure records; it did not independently reconstruct
scientific arrays from test stdout or XML.

The initial warm-cache build failed before reducer compilation. Its stderr
shows an embedding-harness build-script requirement absent from the pinned
current build-script source and environment. That failed exit101, stderr and
closed process records remain retained. A separately prepared empty target
directory, with identical Rust source and unchanged 768MiB/300s build limits,
completed in105.366seconds at667,381,760 sampled peak owned-process bytes. It
also pins the selected Cargo registry sources and Rust sysroot libraries. This
was an explicit cache intervention. The observations do not uniquely prove a
particular Cargo cache/fingerprint mechanism, a reducer source bug or an
unrecorded retry.

All four subsequent QA phases closed successfully with empty owned trees,
unchanged declared input pins and no resource violation. Builds, Python tests,
Rust tests and Clippy use locked/offline uv commands. The warm-cache failure is
separate from these executed tests.

## Complete observed recipes

Both unchanged Kepler read/bin recipes passed fresh A1/A2/candidate comparison
and independent typed-byte readback for this exact new binary: 924 references
in total. All original 14,280 file rows, the 14,242-row quality-selected curve,
25 input and 27 output columns, units, masks and original classes are retained.
The default and documented20-minute cases yield20 and701 rows. Actual counters
confirm the borrowed preparation accepts21 floating columns in each candidate
recipe; installation alone is not counted as execution. Six new role phases
closed under384MiB/300seconds with unchanged declared pins and no resource
violation. These recipes do not complete the selected Kepler-69 transit project
or establish full-state equivalence.

## Exact parameter inequalities and conditional numeric model

A new independent source argument first uses ideal binary RN-even addition at
precision24/53 with unbounded exponents. Every admitted finite input is a
multiple of its lowest input ULP:2**−123 for f32 and2**−385 for f64. The mapped
missing leaves are positive zero. The lattice is preserved by ideal rounding,
so every nonzero exact/rounded intermediate stays above the IEEE normal floor.

After discounting the exact initial−0 additions, a group tree over at most N
actual input leaves has at most N effective roundings along any path. For
N=10,000,000 and u=2**−p, the conservative bound
`B = N * maximum_input_magnitude / (1 - N*u)` and a separate `(1+u)` margin stay
strictly below the largest finite value in both precisions. An earliest-overflow
argument then connects the ideal model to bounded IEEE arithmetic without
assuming a relative-error formula on an operation that already overflowed.
The exact `Fraction` parameter checker passed under the fixed384MiB/300second
policy. It decodes the copied classifier endpoints and checks the inequalities
without Python floats or numerical array sampling.

The checked rational inequalities, analytic lattice/tree arguments, source
mapping and emitted/runtime behavior are distinct obligations. This is a
conditional proof about the arithmetic model, not a machine-checked compiler
or all-domain Astropy equivalence proof. It does not establish signed-zero
parity for a different tree, erase real inexact flags, prove public finishing
arithmetic or discharge aliasing, failure, allocation or full-state gaps.

## Source and static-binary evidence

Independent source review found no new unsafe block, resource/error-path change,
input payload store or Rust scientific addition before the prefix handoff.
Setup C-API calls are outside that source-only absence claim. It checked
integer native-plus-swap decoding, all six sum routes per precision, held mask
leases on clean routes, and the unchanged arithmetic tree. This is bounded
source reasoning, not a machine-checked equivalence proof.

Static review of the actual new binary finds no floating/vector-register
instructions in either preflight dispatcher and confirms prefix completion
before scientific sums. All twelve pairwise modes were inspected. The clean
native f32/f64 leaves are1,146bytes each and omit runtime format, order, NaN and
mask tests; swapped clean leaves use fixed byte swaps. The reviewed kernels
contain no input payload stores, FMA or widening. Independent packed lanes are
retained where the compiler selected them. Static sizes and sites are not
cycles, causal performance measurements or qualified gains.

## Reference endian conversion and full group tails

A separate pinned NumPy2.5.5 source audit resolves a specific premise of the
addition-tree argument. Canonical float descriptors require native byte order;
foreign-endian inputs receive a completed copy of the entire original shape
before reduction. `reduceat` does not use the buffered-iterator flag in this
path. It copies a group's first element, then forwards the complete tail count
once to the selected FLOAT/DOUBLE pairwise loop. No hidden8192-element arithmetic
boundary was found in this source path for the admitted group lengths.

This is a conditional source result, distinct from existing finite65536-row
boundary and8193-row mixed-exponent tests. It does not prove the installed
wheel's dispatch/compiler correspondence, the compiled transfer routine, its
allocation failures or runtime/full-state equivalence. Those obligations
remain explicit rather than being inferred from a passing long-array example.

## Closed helper-component and observed-operator measurements

All twelve helper matrices and both observed bin-operator matrices completed.
They retain **588 complete outputs, 504 timed samples and 16,340 typed array
references**. Each matrix preserves the original fixed12-round A1/A2/R schedule,
all42 saved outputs, raw wall/process/thread endpoints, selected input/output/state
checks and authenticated actual native acceptance. No case was retried, trimmed
or given a higher resource cap.

The helper measures internal `downsample.reduceat(values, starts, nanmean_reduceat)`,
including its genuine finishing tail; R includes pipeline construction, entry
and exit. It is not a complete TimeSeries workflow. Wall medians in milliseconds:

| Rows | Input | A1 | A2 | R |
| ---: | --- | ---: | ---: | ---: |
| 100,000 | f64 native clean | 0.410 | 0.398 | 3.342 |
| 100,000 | f64 bigendian nan | 0.641 | 0.567 | 3.517 |
| 100,000 | f32 native masked | 0.563 | 0.609 | 4.529 |
| 100,000 | f32 bigendian masked | 0.642 | 0.628 | 3.954 |
| 1,000,000 | f64 native clean | 1.809 | 1.833 | 6.318 |
| 1,000,000 | f64 bigendian nan | 16.117 | 16.044 | 6.974 |
| 1,000,000 | f32 native masked | 7.363 | 6.852 | 12.474 |
| 1,000,000 | f32 bigendian masked | 6.096 | 7.195 | 11.269 |
| 10,000,000 | f64 native clean | 20.578 | 24.967 | 40.670 |
| 10,000,000 | f64 bigendian nan | 135.568 | 134.916 | 53.559 |
| 10,000,000 | f32 native masked | 151.282 | 142.001 | 112.717 |
| 10,000,000 | f32 bigendian masked | 450.190 | 442.212 | 118.278 |

The two full observed bin operators retain all columns of the complete selected
curve. FITS reading/preparation is outside their clock; R still includes scope
construction, entry and exit. Their wall medians are:

| Bin operator | A1 ms | A2 ms | R ms |
| --- | ---: | ---: | ---: |
| unfolded_default_bin | 149.774 | 146.223 | 119.255 |
| unfolded_documented20min_default_bin | 177.431 | 180.318 | 126.722 |

**Every one of the14 A/A stability screens failed.** None qualifies a speed
claim. Clean and smaller helper inputs retain material regressions. Historical
medians from206 are not paired controls for a causal specialization gain; even
the unchanged reference medians vary between studies. The static branch removal
and passing numerical gates do not justify broad production promotion.

[Exact helper statistics](results/component-summary207.json),
[observed-operator statistics](results/lightkurve-summary207.json), and the
[descriptive interactive view](descriptive-component-chart207.html) retain
separate clock boundaries. No read/bin, Kepler-69, release or population
performance vote is inferred.

## Current qualification boundary

The two new original-class recipe checks and fourteen timing matrices bind
this exact binary. Historical206 observations are separate evidence. Current
Main's strict x87 metadata failure and the failed203 state limitation remain
explicit prerequisites, without waiver. The specialized scalar path is not
promoted to production. The source-cost review is a future hypothesis; no
proposed authentication cache change is included.

Valid initialized allocation extents, stable bytes and absence of incompatible
live Rust references/writers are required throughout borrowed reads. The GIL
and cooperative leases do not establish universal alias safety across opaque
exporters. Private output ownership differs from the owned binding. Complete
post-arithmetic cleanup, FENV/errno/GC/allocation/reflection/concurrency state,
all-domain failures, release acceptance and population performance remain
unproven. No production promotion, speed qualification or project vote follows
from these finite correctness checks.
