# Development203: guarded Rust default-mean preparation

The current working tree adds Rust preparation for Astropy's original default
`nanmean_reduceat` through `accelerate_binning_pipeline(mean=True)`. Native code
matches NumPy's copied-first-element/pairwise-tail reduction order, preserves
float32 arithmetic and signed-zero singletons, and produces counts for genuine
NumPy finishing arithmetic and masked-class construction. Original classes,
binning, integer reductions and Lightkurve RMSE/nanstd remain reference operations.

**Full-state qualification remains failed and unresolved.** The new output
checks and measurements are diagnostic. They add no release acceptance, coverage
claim or whole-project vote. The engineering denominator remains ten projects,
with **0/10 qualified**; the 100×/90% goal and 80–90% common-function target remain
unmet. See the [supported domain and proof obligations](../../default-mean.md).

The release native image is2,176,056 bytes, SHA256
`21f4f06fad1607686e6bfa7c6edb21e138f39488c2111e43e4b26107b35182d8`.
Python guard revisions have separate retained sources. After measurement, one
module-registration call was reflowed for rustfmt; its exact before-version and
single-replacement proof are retained. Arithmetic files and the measured binary
are unchanged. No new build or performance attribution follows from formatting. These source-tree cohorts are separate from the accepted0.13 wheel
and earlier performance measurements.

## Executed checks

Counts below describe overlapping, source-bound cohorts and must not be added
together as unique test coverage.

| Cohort | Result | Meaning |
| --- | ---: | --- |
| Initial private/native Python |178 passed| Actual kernel, generated-word oracle and buffer/domain checks |
| Release Rust unit suite |118 passed| Current native source, including the new preparation kernel |
| Strict release Clippy |passed| All targets; warnings rejected |
| Source Ruff / Rust formatting |initial Ruff passed; one registration-format failure retained| Corrected whitespace-only source passed both checks |
| Current broad core |650 passed,1 failed| Strict complete-state guard assertion remains failed |
| Current optional Lightkurve profile |301 passed| Selected library, callback/lifecycle, native and observed-case tests |
| Benchmark controller/readback |21 passed| Actual exit mapping, corruption/failure refusal and four generated fixtures |

The core failure is
`test_read_only_guard_restores_complete_nonzero_metadata_and_actual_errno[default]`.
The complete46-byte image differs at byte22, within the x87 instruction metadata.
Earlier revisions also retain their failed state, keyword-callback and fixture
checks. The current keyword fix rejects non-exact string keys before comparison;
all six callback regression cases passed. An isolated fault-injection fixture
correction is distinguished from the production guard changes.

Twenty-four strict warmed reducer-state tests passed in selected cohorts,
including the current profile. They compare every captured byte from equal
seeded entry images and require actual native acceptance. Their armed window
excludes scope construction/entry/exit. A passing selected window does not erase
the broader failed gate or establish all-state equivalence.

## Controlled state observations

A fixed2048-observation experiment retained all complete before/after images:

| Operation | Calls | Image differences |
| --- | ---: | ---: |
| Python no-op |512|0|
| Integer-only Python |512|29|
| Native capture |512|1|
| Current guard |512|2|

All32 differences were confined to x87 instruction/opcode/data metadata. Other
captured fields, including rounding, exception flags and actual errno, matched.
All changed intervals had zero guest-reported context switches. That observation
does not exclude other asynchronous effects or identify the cause. It also does
not prove guard neutrality. No field or assertion is masked or normalized.
The raw control body is SHA256
`3670e367f9ac451c01a9b93bf3f0be235028ce01dc979c92b638c599bfc6ed11`.

The substantial read-only guard runs inside capture/restore `finally`. Its
synchronous argument assumes no asynchronous state changes or callbacks, stable
trusted bindings and successful capture/restore on the qualified ABI. Bootstrap,
return/capture windows and the full native/private object graph remain open.
Restoring metadata after genuine arithmetic would overwrite changes also seen
in Original controls; no such compensation is applied.

## Complete observed output checks

Both unchanged Kepler read/bin recipes completed fresh A1/A2/R processes and
independent standard-library payload readback:

| Public call | Output rows | Typed references checked | Actual native means |
| --- | ---: | ---: | ---: |
| Held `curve.bin()` |20|462|21|
| Held `curve.bin(time_bin_size=20*u.min)` |701|462|21|

The genuine reader selects14,242 of14,280 rows using its original quality policy.
All25 input and27 output columns, original classes, masks, units, time format,
headers, metadata and selected input/restoration observations are retained.
Each candidate processes299,082 floating input rows across its21 reductions;
three integer reductions and one RMSE use Original behavior. Counts establish
actual execution, rather than installation alone. Complete retained NPY bytes
and descriptors match both Original roles. Live Python object identity, callback
and runtime execution observations remain source-bound producer evidence.

These are selected output gates, not a proof of complete hidden-state parity or
the selected Kepler-69 transit-search workflow. Their admissions explicitly bind
the failed state gate and diagnostic-only scope.

## Fixed benchmark matrix

The predeclared matrix has12 generated components:100k,1m and10m rows, each with
native float64 clean/plain, big-endian float64 with NaNs, native float32 masked,
and big-endian float32 masked variants. Each group contains100 rows. This is an
explicit subset of factors, separate from observed astronomy data. Two further
cases measure the observed held `curve.bin` calls above.

Each complete case retains42 outputs and84 input before/after manifests. Three
preflights and one warmup per role precede12 timed A1/A2/R rounds. All six role
orders occur twice. Paired ratio-of-medians bootstrap intervals use2000 fixed,
exact-rational resamples with seed20261209. Wall, process and thread CPU clocks
are retained. No sample is removed or corrected. A/A stability requires its
entire95% interval inside[0.95,1.05]; a local100× indicator also requires the
speed interval's lower bound at least100. All publication/full-state/coverage
qualification flags remain false regardless of those indicators.

Candidate clocks include scope constructor, entry, owned packing and cleanup.
Component clocks measure the reduction helper; observed clocks measure `.bin`.
Imports, input generation, `.read`, output snapshots and hashing are outside the
clocks. Each candidate must confirm actual native acceptance and complete saved
selected-output parity. GC is controlled during timed calls; that excludes GC
callback interleaving from this measurement boundary.

Policy: one CPU/numeric thread,384 MiB sampled owned-process RSS with512 MiB
reserve,1200-second outer/1100-second new-call deadlines, and512 MiB artifacts
per case. Refusals and partial runs retain their original size and evidence.
There are no retries, input reductions, outlier removal or oracle substitutions.
The original design and a pre-clock addendum retain the public-factory source
correction and the failed state prerequisite explicitly.

All14 cases completed once and passed independent selected-output readback:
**588 outputs,1176 input manifests and504 timed samples**. The timing readers
checked16,340 typed references; the separate whole gates checked924 more.
Every A/A stability screen failed, and no100× lower bound was met. All ratios
below are descriptive, with no qualified speed claim. Ratios below1 favor
Astropy on that measured boundary. The maximum sampled process-tree RSS was
371.7 MiB. No resource refusal or automatic retry occurred.

| Case | Rows | A1/R ratio | Descriptive95% interval | A/A95% interval | Peak MiB |
| --- | ---: | ---: | --- | --- | ---: |
| medium100k_f64_native_clean | 100,000 | 0.067 | 0.042–0.078 | 0.888–1.002 | 132.4 |
| medium100k_f64_bigendian_nan | 100,000 | 0.403 | 0.278–0.512 | 0.995–1.436 | 132.6 |
| medium100k_f32_native_masked | 100,000 | 0.278 | 0.200–0.475 | 0.853–1.807 | 135.9 |
| medium100k_f32_bigendian_masked | 100,000 | 0.169 | 0.127–0.321 | 0.746–1.405 | 130.1 |
| large1m_f64_native_clean | 1,000,000 | 0.178 | 0.141–0.237 | 0.489–1.226 | 148.5 |
| large1m_f64_bigendian_nan | 1,000,000 | 1.088 | 0.756–1.356 | 0.703–1.594 | 146.1 |
| large1m_f32_native_masked | 1,000,000 | 0.383 | 0.264–0.448 | 0.708–1.065 | 141.6 |
| large1m_f32_bigendian_masked | 1,000,000 | 0.381 | 0.292–0.700 | 0.603–1.405 | 148.8 |
| super10m_f64_native_clean | 10,000,000 | 0.106 | 0.088–0.128 | 0.804–1.178 | 286.9 |
| super10m_f64_bigendian_nan | 10,000,000 | 2.086 | 1.928–2.804 | 0.827–1.241 | 371.7 |
| super10m_f32_native_masked | 10,000,000 | 0.417 | 0.363–0.508 | 0.901–1.326 | 301.1 |
| super10m_f32_bigendian_masked | 10,000,000 | 0.506 | 0.460–0.554 | 0.815–0.994 | 304.6 |
| unfolded_default_bin | 14,242 | 1.305 | 1.057–1.462 | 0.857–1.115 | 303.9 |
| unfolded_documented20min_default_bin | 14,242 | 1.481 | 1.273–1.751 | 0.890–1.238 | 306.7 |

These observations expose substantial overhead on several component boundaries.
They do not justify enabling the kernel as a general performance improvement or
transferring the older202 timings to this source. A later revision must retain
these measurements and validate any performance change separately.

The [relocatable packet](packet02/MANIFEST.json) contains4,086 logical members,
1,648 unique bodies and432 NPY file aliases. Its53 semantic checks include all14
complete timing matrices, actual test outcomes and state-control images. The
[separate relocated verification](verification.json) passed with no scientific
imports or reexecution. A Python-level open/list audit allowed only the copied
packet and trusted Python base prefix; it recorded6,168 opens,5 listings and no
denied accesses. This is an audit of those Python events, rather than a kernel
syscall trace. Three independent manifest/object/tool corruptions were rejected
for their expected reasons.

The first package attempt failed because a copied reference manifest was
incorrectly requested as a self-contained packet. The corrected configuration
validates that copy's bytes and its original packet's complete inventory
separately. The failed manifest and all its object bodies remain preserved.
An initial relocation attempt rejected a staging bytecode-cache path; the
successful run uses a relocated cache prefix with the same access policy.
[Posthoc records](posthoc/) retain both failures and corrected checks.

Download the [standalone evidence bundle](evidence.tar.gz), follow
[VERIFY.md](VERIFY.md), or inspect the [publication checks](publication-check.json).
The immutable packet's earlier report/ledger snapshots predate these posthoc
links; its data and qualifications have not been changed.

## Reuse

```sh
uv run --offline --locked --no-sync python -B -m benchmarks.default_mean --list
uv run --offline --locked --no-sync python -B -m benchmarks.default_mean \
  --case medium100k_f64_native_clean --output /fresh/output --cpu 1
```

The optional observed benchmark uses the pinned Lightkurve uv environment
specified in the [Lightkurve benchmark guide](../../lightkurve-benchmarks.md).
Older [development202 evidence](../development202/REPORT.md) remains byte-for-byte
unchanged and belongs to its own gap/index-only source/native revision.


Manifest SHA256: `c4d9530923e24b2d4efc2a00e7aad6484d29f73b8d1941d34fa333933a1fc944`.
