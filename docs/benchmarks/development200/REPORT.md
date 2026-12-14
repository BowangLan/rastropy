# Development200: explicit time-series reductions

Rust-backed explicit nanmedian and native-float nanmean callbacks are integrated
with the original Astropy classes, bin construction and output construction.
The 100,000-row generated public workflow measured 2.69× (95% interval 2.62–2.83×), and the
10-million-row private median component measured 20.62× (16.98–26.50×), with passing full
A/A screens. Three other completed timings are inconclusive_AA. None qualifies
100×. Whole-project qualification remains 0/10; no population 90% claim follows.
These are experimental working-tree additions to 0.13.0, not new wheel or
full-suite acceptance. [API contract](../../downsampling.md),
[runnable benchmark](../../timeseries-benchmarks.md).

## Source and workflow selection

The official Astropy 7.2.4 [Kepler analysis recipe](https://github.com/astropy/astropy/blob/v7.2.4/docs/timeseries/analysis.rst)
uses explicit np.nanmedian with 20-minute bins and its own exact all-NaN ignore
rule. All 14,280 physical rows and 20 columns, including four entirely NaN PSF
fields, are retained. Original reader output has 701 bins and 21 output columns.
The untouched 1,457,280-byte FITS has SHA256
`b648bf31893ab3eca26260d6c3077ac0e650b712823ae1134381d356fdf64cba`,
from astropy-data commit 268364ef8954367a4d3defadd6bf5fc8b1445542.

The selected [Lightkurve code](https://github.com/lightkurve/lightkurve/blob/3d79898eff31b261189bd936d4fad8d2f2e4610a/src/lightkurve/lightcurve.py#L1558)
and released 2.6.0 module are byte-identical in the retained research. Its default
binning already forwards Astropy's optimized default nanmean helper, so this
change makes no default-Lightkurve speed claim. This research adds an official
workflow, not a usage-frequency estimate or a new project vote.

The observed original helper census has 19 callable fields and 13,319 Python
median calls. The admitted candidate records 19 native reductions, 271,320
field-rows, 13,319 groups, 19 packs, two genuine integer-Column first-group
replays, four genuine all-NaN first-group replays and 2,800 remaining ignored
all-NaN native groups. Default optimized mean remains original.

## Correctness evidence and retained failures

95 native differential cases passed on the actual binary; they are retained
inside a broader historical integration cohort that failed. That whole cohort
is not relabeled passed. The corrected public cohort passes 176 cases, including
18 buffered-mean regressions and five genuine hardware-control cases. The
benchmark harness passes 15 checks. Earlier import/buffer integration passes 251
cases separately. The release Rust suite passes 97 tests; strict Clippy,
formatting and relevant Ruff checks pass. These are finite checks, not a formal
all-input proof or a complete project test run.

A real public adapter error was found: for a 65,536-element cancellation-heavy
last group, four integer/byte-swapped routes produced 4/65536 instead of the
reference 5/65536. Individual integer representability did not justify changing
NumPy's buffered sum order. Every integer-Column or nonnative-float nanmean
now delegates the complete original call before packing/native arithmetic.
Native-endian float means and admitted medians remain eligible. Failed source,
XML and the amended 18-case tests are preserved. Other retained failures include
an observer that initially did not encode FITS Undefined, a missing reference
__all__, source-guard/property/code-constant mistakes and rejection of CPython's
ordinary string warning filters. Failed cohorts and probes keep their original
status and source bodies. The zero-call measurement-preparation AST literal
error and corrected preparation are also retained; they produced no timing retry.

Independent stdlib readers compare complete A1/A2/R Kepler snapshots: 207 saved
NPY arrays, all selected input/output descriptors and exact match to the closed
original reference. Generated 100k public validation checks 60 array references;
each 10m component checks 15. All retained primitive headers/payloads are checked.
Live classes, layout/ownership/alias facts, warnings, registry transitions and
execution counters remain producer observations. Snapshot access can warm lazy
state; this is not a cold-first-use or all-private-cache proof.

## Fixed timing matrix

Twelve rounds contain all six A1/A2/R permutations twice, seed 20261209; one
warmup per role and three full preflights precede 36 timed samples. Every 42-call
case retains every output. R includes fresh scope construction/entry/exit inside
the clock. All inputs, masks, NaN payloads, signed zeros, units and dual-JD Time
are retained. GC is collected before clocks and disabled inside all roles.
The 2,000 paired bootstrap draws use exact rational medians/quantiles. No outlier
removal, sample correction or automatic retry is used. The entire A/A 95% interval
must fit [0.95,1.05]; 100× qualification also requires speed lower endpoint ≥100.

| Boundary | A1/R median | Speed 95% interval | A/A 95% interval | A/A screen |
| --- | --- | --- | --- | --- |
| Observed Kepler, full operator | 10.77× | 9.38–13.35× | 0.91377–1.29514 | fail; inconclusive |
| Observed Kepler, read + operator | 3.69× | 3.12–4.15× | 0.99258–1.20382 | fail; inconclusive |
| Generated 100k, full public operator | 2.69× | 2.62–2.83× | 0.95625–1.04685 | pass |
| Generated10m/100k groups, private mean | 20.61× | 15.39–23.30× | 0.90910–1.00096 | fail; inconclusive |
| Generated10m/100k groups, private median | 20.62× | 16.98–26.50× | 0.95064–1.04015 | pass |
| Generated1m, full public operator | — | — | — | reference resource refusal |

The five complete cases have 210 exact checked outputs and 180 timed samples.
Ratios in failed-A/A rows are descriptive, without a qualified speed effect.
The 20.62× result is a private reduction component, not a full public workflow.

The original 1m reference A1 exceeded the fixed 384 MiB owned-tree limit before a
complete output. Controller peak 403,943,424 bytes; 150.7005 seconds; source pins
unchanged and owned tree cleaned. The partial inputs and refusal remain in the
six-case matrix. There is no A/A, A/R or timing admission for this case, no
smaller substitute and no retry. Other admitted cases remain unchanged.

All science lanes use CPU 1 and one numerical/build thread. Science QA allows
384 MiB owned RSS,512 MiB reserve and 300 seconds; native build/RustQA allows 768 MiB
and 300 seconds. Timing allows384 MiB and 1,200 seconds, with an 1,100-second new-call
cutoff. RSS/process discovery is sampled, not continuous allocation enforcement.
Source/runtime/input maps are checked before/after; original broad historical
maps remain unchanged. New phases explicitly select actual Main runtime/source,
excluding unrelated historical ctapipe runtime and ZTF bodies from new checks.
Wall/process/thread clocks and cgroup/context-switch/fault/frequency observations
are retained outside clocks and never used to filter or correct a sample.

The reusable `uv run --locked --no-sync python -m benchmarks.timeseries` command
has six fixed presets and automatic runtime/source identities. Its one observed
engineering integration run completes all 42 comparisons under a separately
closed Root controller. It remains publication_qualified=false and contributes
no additional fixed-matrix speed case or replacement sample. Its independent
readback and 15 focused tests are preserved.

## Equivalence status and remaining obligations

Source reasoning supports bounded finite integer preflight, owned snapshots,
finite-order statistics, selected sum/division trees, whole-original delegation
for rejected packing routes and selected restoration logic. No formal universal
equivalence theorem is claimed. All binary/runtime/ISA and stable unmodified
input/runtime premises remain explicit in the API contract and audit.

Numerical/source validation is empirical across declared finite fixtures. Full
FENV/errno, hidden/private state, allocation/refcount/GC timing, temporary object
graphs, asynchronous mutation/signals and arbitrary reflection remain unproved.
In particular NativeNone after arithmetic can precede genuine fallback without
restoring all incoming state; selected guards do not authenticate every
transitive NumPy wrapped implementation. Arbitrary in-memory helper mutation is
outside the admitted unmodified-runtime assumption. Sufficient memory and no
concurrent foreign writes are assumptions, not proved equivalence conditions.

The 1m reference refusal motivates a source-only follow-up on the quadratic
full-array gap loop and Python index-relabel dictionaries/lists. Actual gap
counts, live allocation locations and causal attribution were not measured.
An exact extended-precision gap scan and dense native relabel are proposals,
not implemented, timed or credited results. Full longdouble precision,
strict boundary predicates and original index semantics must be retained.

## Immutable packet and reproduction

[MANIFEST.json](MANIFEST.json) pins [evidence.tar.gz](evidence.tar.gz). It preserves
raw and controller artifacts, failures, all producer/research versions, current
Main/native/CLI/test bodies and exact source/runtime locators. SHA-addressed
objects plus hardlink aliases deduplicate only equal full bytes; no NPY/JSON or
source is normalized. Unrelated old installed environments/data remain external
locators. The archive is a source-bound evidence packet, not a portable wheel.

[verification.json](verification.json) records independent integrity/NPY/status
and all-five exact statistics recomputation. [VERIFY.md](VERIFY.md) gives the
standalone stdlib command. Cryptographic collision resistance and trust in the
archived reviewed stdlib readers are explicit assumptions. Verification does
not reproduce live classes, execution, hardware state or historical sampling.
The overall 100×/90% target remains unmet.
