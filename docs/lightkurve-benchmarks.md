For clipping with the original Lightkurve method and an offline replay of
the complete transit tutorial, see the [Kepler-69 results](benchmarks/development214/REPORT.md).
The [clipping contract](sigma-clip.md) and [time index guards](downsampling.md)
describe the new supported inputs.

## Binning

The experimental `accelerate_binning_pipeline(mean=True)` scope reaches binning
through original Astropy function aliases, including aliases already imported
inside Lightkurve. It retains original classes, mission time and binning. Its
current 203 default additionally uses Rust preparation for the same original
mean identity; genuine NumPy finishing and Lightkurve RMSE/nanstd remain.
`mean=False` selects gap/index work without a newly enabled mean owner. Ordinary
imports install no patch. [Current default-mean contract](default-mean.md).

```python
import lightkurve as lk
from rastropy import accelerate_binning_pipeline

curve = lk.read("original-kepler.fits")
bin_curve = curve.bin  # A method held before entry also reaches the scope.
with accelerate_binning_pipeline() as scope:
    binned = bin_curve()
print(scope.snapshot())
```

Lightkurve's public API defaults to mean binning with half-day bins; populated
flux uncertainties use its RMS error reducer. The checked implementation is
released **Lightkurve 2.6.0**. The gap/index portion retains those original
operations. Current 203 also
replaces the admitted default mean's NaN/mask/sum/count preparation through the
owned helper binding; it retains the original division/NaN/masked-class tail.
RMSE/nanstd stay fully genuine. Historical202 results below concern the older
gap/index-only source and must not be presented as new mean-kernel evidence.
[Official API](https://lightkurve.github.io/lightkurve/reference/api/lightkurve.LightCurve.bin.html),
[pinned released source](https://github.com/lightkurve/lightkurve/blob/v2.6.0/src/lightkurve/lightcurve.py).

The gap owner temporarily changes the existing aggregate function object's
`__code__`, preserving identity, arguments, defaults and original globals.
Current 203 also owns or reuses the actual `reduceat` binding through a separately
observed reduction scope; the mean function object's code is not replaced.
Previously held aliases therefore reach it. Thirty other original
statement ASTs and source locations are checked unchanged. Unsupported reducers
use the literal original gap loop at that workpoint; earlier index work can
still have accelerated. All records describe reached workpoints, not calls that
failed earlier. Current 203 records its separate default-mean reduction owner;
`mean=False` does not create one. An existing outer owner keeps its configuration.

Scopes are single-use and require entry/exit on the main thread in the owning
context. Nesting, reuse and foreign exit raise ownership errors. Disabled
acceleration, `use_backend("astropy")`, unsupported numerical controls and source
or binding changes enter passively. Exceptions restore owned code and hooks.
Foreign code changes are preserved and reported after cleanup; a body exception
retains precedence. Foreign threads and inactive/foreign-context helper frames
use the literal loop, including frames still running after exit. Copied contexts
can carry the owner's activation capability. Inputs and runtime bindings must
remain stable during a call.

Admission uses the pinned CPython 3.12.16, Astropy 7.2.4, NumPy 2.5.5,
PyERFA 2.0.1.5 GNU/Linux x86-64 runtime, default NumPy error policy and verified
hardware controls. The helper retains original long-double time comparisons;
Rust operates on the resulting integer intervals. Its bounds are 10 million
rows, 1 million gaps and 128 MiB of additional buffers; an actual process can
need substantially more memory. Unsupported helpers retain the original path.
Source-authenticated, already-loaded Lightkurve 2.6.0 BKJD/BTJD classes can extend
the guarded index domain; no Lightkurve import or registry modification occurs
just to acquire that capability. Folded/TimeDelta, TESS, missing-error and
multi-product workflows need their own complete parity gates.

A bounded preparation cache reuses authenticated helper configuration and
compiled templates. Every owner gets a fresh weak helper, installed code,
records and counters. Sources, functions, classes and live bindings are checked
before reuse. It caches no input arrays, bin outputs or native numerical answers.

## Historical development202 source and outcomes

The frozen202 focused library cohort passed **457 checks**; the isolated optional
Lightkurve profile passed **106**, including observed Kepler cases. Six fresh
A1/A2/R roles also completed for the two cases below. Independent stdlib readers
checked **462 typed array references per case**, including input before/after
and complete outputs. Those cohorts precede the separate CLI source-root patch;
**11 focused CLI checks** subsequently passed, including both observed cases. These source-tree
checks add no installed-wheel or full-suite acceptance.

| Fixed case | Genuine public call | Input/output | Actual candidate reach |
| --- | --- | --- | --- |
| `unfolded_default_bin` | Held `curve.bin()`; all defaults | 14,242 rows/25 columns → 20 rows/27 columns | Four native indexed gathers; two no-gap decisions |
| `unfolded_documented20min_default_bin` | Held `curve.bin(time_bin_size=20*u.min)`; default reducer | Same input → 701 rows/27 columns | Four native indexed gathers; two native gap blocks, each with 96 gaps |

The physical official Kepler file retains all 14,280 original rows; the genuine
reader's default quality policy selects 14,242. The benchmark adds no cuts,
NaN removal, folding, normalization or column changes. It preserves the full
14,280-element `QUALITY_MASK` metadata, BKJD/TDB, headers and FITS Undefined
values. The 20-minute parameter transfers the official Astropy same-file example
to Lightkurve's public API; it does not reproduce that example's explicit median
reducer. [Official Astropy example](https://docs.astropy.org/en/stable/timeseries/analysis.html).

## Historical202 optional benchmark and current API caution

The commands below describe the reusable operator boundary. The closed202
measurements remain bound to their own gap/index-only source and native binary.
Running a corrected current tree is a fresh experiment requiring fresh complete
correctness/counter/output gates; it does not inherit or rewrite those outcomes.
The new203 complete observed output gates passed independent selected-byte
readback with21 native means per case. They remain diagnostic because the
broader core run retains one strict floating-state failure. Fixed benchmark
outcomes are recorded separately in the [203 report](benchmarks/development203/REPORT.md)
and [default-mean contract](default-mean.md). No whole-project vote is added.

## Run the optional benchmark

Lightkurve is an optional benchmark dependency. Use a normally resolved uv
profile with CPython 3.12.16 and these exact dependencies: Lightkurve 2.6.0,
Astropy 7.2.4, NumPy 2.5.5, PyERFA 2.0.1.5 and SciPy 1.18.1. The checkout must
contain its release Rust extension from the documented uv/maturin setup. Keep
this profile separate when its dependencies differ from the repository's core
environment. The CLI reports unsupported if required versions, source bodies,
native origins or input identity differ.

```sh
uv run --project /path/to/lightkurve-profile --directory /path/to/rastropy \
  --locked --no-sync python -B -m benchmarks.lightkurve --list
uv run --project /path/to/lightkurve-profile --directory /path/to/rastropy \
  --locked --no-sync python -B -m benchmarks.lightkurve \
  --source-root /path/to/rastropy --all --kepler /path/to/original-kepler.fits \
  --output /fresh/output --cpu 1
```

`--source-root` explicitly selects and validates the checkout's Python/native
package origins inside each child, after original functions are held. It does
not install the checkout or alter the environment's `.pth` files. Without that
flag, the normally installed package must supply the validated candidate.
Use `--case NAME` for one case. `--fetch-kepler` explicitly acquires the exact
checksum-pinned original file instead of `--kepler`; there is no generated
replacement. Output directories must be fresh. Cases run serially.

The resident-input operator clock covers the **entire unchanged `curve.bin`
call**. R also includes constructing, entering and exiting a fresh scope.
Imports, source checks, original FITS reads and independent observations are
outside clocks for every role. The first R preflight may populate immutable
source preparation caches; this is a warm-process boundary, not cold startup or
read-plus-binning performance.

Each case retains three preflight outputs, one warmup per role and twelve
balanced A1/A2/R timing rounds: **42 complete calls, including 36 timed samples**.
All six role orders appear twice, shuffled with seed 20261209. A1/A2 equality is
checked before R admission. Every output and input before/after manifest is
retained and checked; typed content-addressed NPY storage deduplicates equal
bytes without normalizing them. Native counters must match the first admitted
R preflight throughout. No sample is removed, adjusted, retried or substituted.

The primary wall statistic uses 2,000 paired bootstrap draws with exact rational
medians. The entire A/A 95% interval must lie inside [0.95, 1.05]; a 100× local
indicator additionally requires the speed interval's lower endpoint to reach
100. CPU clocks and runtime telemetry are diagnostics. GC is collected before
and disabled during every role's clock, then restored. This does not establish
ordinary full-recipe GC-schedule equivalence.

Each child uses one CPU/thread, a 384 MiB sampled owned-tree RSS cap, 512 MiB
entry reserve and 1,200-second outer timeout. Artifacts are limited to 512 MiB,
including at most 480 MiB of typed blobs. Estimates and sampled RSS are not a
continuous kernel-enforced memory bound. Failures/refusals retain partial data;
there is no smaller input substitution. Independent publication readback also
requires a collected external process-tree receipt and source pins.

Both fixed matrices completed and independently checked all 42 outputs and
84 input-before/after manifests per case: **6,517 typed array references per
matrix**. The observed wall ratios were 1.72380× for all defaults and 1.92788×
for 20-minute bins. Their paired 95% speed intervals were [1.39870, 1.95514]
and [1.59218, 2.32153]. Both A/A intervals exceeded [0.95, 1.05], so both
verdicts are **inconclusive_AA**. All samples remain in the
[closed report and evidence](benchmarks/development202/REPORT.md); these
ratios do not qualify a performance claim. Complete numerical payload equality and the
recorded warnings/input/restoration observations are empirical finite-fixture
evidence. Live classes, units, masks, aliases and execution facts remain producer
observations bound to their sources. Full FENV/errno, hidden state, allocation,
refcounts, GC timing, asynchronous signals, traps and reflection equivalence
remain unproved. These small unfolded cases do not replace the selected
Kepler-69 transit workflow or establish medium/large coverage, 100× speed,
population frequency or the 90% goal. Whole-project qualification stays **0/10**.
