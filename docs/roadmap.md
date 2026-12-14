# Evidence needed to reach the original performance target

The original ambition is a drop-in Astropy alternative delivering 100x speed for
80–90% of common astronomy workflows. The current implementation does not
establish either the speed or prevalence claim. It provides a Rust-backed subset,
reference fallbacks for a broad import surface, differential tests, and a
benchmark harness. Reference forwarding supplies compatibility; it does not
count as independently implemented or accelerated coverage.

## Define the denominator before claiming coverage

Build a versioned, opt-in workload corpus from observational and computational
astronomy: photometric imaging, spectral extraction, survey catalogs, coordinates
and crossmatching, FITS/Table I/O, units, time scales, WCS, cosmology, and modeling.
For each representative script, record provenance, dataset size, public APIs
used, operation counts, elapsed-time shares, peak memory, required accuracy,
warning/error behavior, and hardware. Frequency of an API name alone does not
measure how much of a scientist's work becomes faster.

Publish separately:

* The fraction of workflows whose complete output and required behavior pass
  differential validation.
* The fraction containing a verified native accelerated operation.
* The fraction whose complete elapsed time improves, and the fraction reaching
  100x, under declared memory and accuracy constraints.
* Coverage weighted by actual workflow frequency, with the sampling method and
  uncertainty stated. Raw API counts are a separate inventory.

Amdahl's law constrains complete workflows. If an unchanged stage consumes 10%
of baseline runtime, making the rest instantaneous still limits total speedup
to 10x. Achieving 100x requires unchanged stages to consume less than 1%, plus
sufficient gains in the accelerated stages. This is a runtime bound, not a claim
that any particular percentage of API names implies a speedup.

## Prioritize measured work

1. **Validate the existing candidate gains.** Reproduce current kernels on
   independent hardware with equal thread budgets, the same inputs and
   validated outputs. Compare direct convolution to Astropy direct convolution
   and also to Astropy FFT convolution, which can change the conclusion about
   a suitable production baseline. Report algorithm choice and implementation
   language separately. Keep unsupported cases in the denominator.
2. **Profile whole scripts.** Use dispatch auditing to identify how often guarded
   paths run and how much time remains in reference code. Select the next work
   from measured frequency multiplied by recoverable runtime, then account for
   implementation risk and numerical obligations. Do not assume catalog or image
   workflows dominate without a source population.
3. **Add broadly useful native paths.** Potential candidates include masked and
   axis-wise sigma clipping, full distance/motion coordinate transforms,
   crossmatching, repeated unit conversion, FITS/table I/O, time-scale physics,
   distorted/non-TAN WCS and broader masked/Quantity aggregation.
   Default median clipping, axis MAD, sparse missing-data filtering, plain
   ICRS/Galactic directions, radiation/neutrino cosmology, ordinary TAN,
   supported integer catalogs and selected grouped payload reductions now have
   guarded implementations. Remaining dtype/frame/domain fallbacks are
   documented. Unimplemented paths are candidates to profile and measure,
   not promises that each can be made 100x faster. Astropy already uses optimized
   numerical and compiled code in many of these areas.
4. **Address large-data memory.** Add chunking and streaming where semantics
   permit it; measure contiguous and strided inputs, memmapped FITS and tables,
   output allocation, and peak live storage. FFT padding and temporary complex
   arrays can make a fast operation unusable on the largest dataset. An
   out-of-core algorithm needs its own supported domain and I/O-aware baseline.
5. **Expand only with parity evidence.** Each path needs an explicit fast domain,
   an exact fallback boundary, reference failure and warning tests, mutation and
   aliasing checks, and a numerical error contract. New Astropy versions require
   renewed differential validation before expanding the supported version range.

## Improve representativeness and measurement

Current synthetic survey-style inputs make sizes, seeds and distributions
reproducible; they do not substitute for archived observational data. Add
user-supplied and public datasets with checksums, licenses, preprocessing records,
missing-value patterns, and frozen expected outputs. Keep a held-out corpus to
avoid optimizing only the benchmark inputs. Network downloads belong in an
explicit data-preparation command, outside timed execution and ordinary CI.

Run medium, large and super-large tiers only when the host can hold the full
working set. Publish skipped tiers and their reason. Record process isolation,
software lockfiles, CPU and memory limits, per-backend RSS, warmup policy, raw
samples, first-call costs, I/O inclusion, and numerical comparison results.
Confidence intervals and paired timing distributions matter more than a single
best timing. A 100x result for one favorable large kernel must remain attributed
to that kernel and dataset size.

Add independent machines and repeat runs across days before introducing
performance regression gates. Use accuracy gates for all runs and performance
gates only where timing variance is sufficiently small. Check identical dtype,
shape, units, masks, copy semantics, and state transitions before including a
sample in speed summaries. Keep fallback executions visibly attributed.

## Remaining proof and compatibility work

Numerical differential tests provide empirical evidence over tested points.
They do not prove equivalence over a continuous parameter domain or all Python
objects. The current cosmology quadrature needs a rigorous error bound, and
reference integration itself has known precision discrepancies outside the
selected native domain. FFT convolution has rounding differences from direct
summation. Sigma-clipping decisions near numerical boundaries need conservative
fallback and adversarial tests. Each expansion must preserve or sharpen these
contracts rather than quietly broadening tolerances.

The alias architecture deliberately shares Astropy classes and registries for
unaccelerated imports. Validate source and built-wheel installations on supported
Python/OS/architecture combinations, optional dependencies, extension imports,
resources, serialization, thread/context isolation and import ordering. Exact
class identity and serialized byte identity for the accelerated cosmology class
remain different from the reference. Deep imports into Astropy's private modules
should be treated as a compatibility risk rather than a stable acceleration API.

An independent implementation that removes the Astropy dependency would require
substantially more API, numerical, I/O and registry work. Broad import coverage
through reference delegation must stay explicitly distinguished from that goal.

## Current expanded evidence

The 0.2 extension adds common default statistics, missing-data imaging, Planck
realizations and coordinate directions. Calibration also found native pair
angles can be slower than NumPy on very large arrays; size gates retain the
reference there instead of counting an unhelpful Rust route as progress.
Coordinate transform eligibility handles explicit frame-graph customizations,
near-pole conditioning and the 0/360 longitude cut. Partial sensitive catalogs
use reference subsets rather than discarding valid bulk acceleration.

The expanded benchmark inventory is a selected, unweighted corpus. Neither its
case fraction nor its accelerated-category count is the requested population
coverage proof. Dense missing-data controls and delegated operations remain in
the report, including regressions and inconclusive timing. The initial source
and results are preserved; fresh reports require matching source hashes before
and after execution. Work remains to reach 100x across 90% of actual workflows.

The 0.3 extension adds robust biweight estimators, event-mode segmentation,
integer catalog grouping/uniqueness/unique-key joins, ordinary TAN transforms
and reference-calendar/native-string time formatting. A combined catalog case
measures their composition. These domains reduce previously unaccelerated work;
they do not establish a population-weighted coverage percentage. At that revision, duplicate joins,
non-TAN/distorted WCS, non-string time algorithms and broad I/O remain major
reference paths. Explicit class-identity, registry-proxy and serialization
limits are part of the compatibility contract.


## 0.4 extensions and verification priorities

The current extension removes more internal composition gaps: direct datetime64
integer counts avoid Unicode assembly/parsing after ERFA calendar conversion;
local grouped aggregation can reduce supported float64 columns in one Rust call
instead of invoking Python per group; signed finite/explicit-fill convolution
supports compatible reference Ricker filters; uniform histogram counting uses
actual reference edges and named-block edges can reuse native event DP. Each is
a guarded domain with differential evidence, not a new claim about popularity
or completion of the 90% objective.

Prioritize complete workflows where these operations actually dominate. In
particular, record how much grouped work remains in Quantity, MaskedColumn or
custom callbacks, how often a signed filter requires missing-data interpolation,
and whether histogram weights/density or other edge rules retain most runtime.
Those routes intentionally delegate. Ordinary sum/mean grouping already has a
reference fast path; forcing Rust is not itself progress. Calendar assembly does
not replace ERFA, leap handling or time-scale physics, and supported kernel
filtering does not implement a general wavelet-transform API.

Keep exact integer comparisons separate from floating budgets. The prior
allclose gate could lose distinctions above 2**53; the current gate uses exact
integer/bool/unsigned comparisons. The
[supplemental historical replay](benchmarks/catalog/strict_integer_replay.json)
verifies the six affected wide-ID fixtures using their original 0.3 binary and
matching sources under the strict gate. Their old timing artifacts and manifests
are retained. New 0.4 measurements need their own frozen implementation hashes
and cannot borrow that replay as performance or global parity evidence.

The [103-row API inventory](api-inventory.md) is a concrete planning list with
native, partial and reference routes. It is not a usage census. The next
completion evidence still requires representative workflow sampling, held-out
observations, supported-platform validation and measured complete pipelines.
Storage-ownership flags/base chains, local class identity, format registry views,
private hooks and serialized restored-class differences remain explicit gaps;
these extensions do not make them disappear.

## 0.5 multi-key catalog indexing

Grouping and uniqueness now admit one to eight distinct named boolean or
signed/unsigned integer keys at the existing minimum row count, including all
1/2/4/8-byte integer widths and full uint64 values. Integer encoding and stable
radix passes preserve key priority and input order for equal tuples without
float conversion. Keys are visited from last to first; the earlier single-int64
route remains in place. Reference container construction and snapshot guards
remain part of the [table contract](table.md). The integer/permutation reasoning
is mechanical, not a machine proof of wrappers, bindings or every state change.

The observed all-band photometry pipeline's source/band grouping is now eligible
for native indexing, addressing one measured reference stage in that particular
workflow. Fresh results will appear in the
[multi-key experiment](benchmarks/multikey/results.md); prior reports keep their
original sources and attribution. Runtime gains and any costs from encoding or
wide payload copying must be measured, including appropriate existing-algorithm
controls. No performance number or popularity-weighted coverage follows from
eligibility alone.

Actual masked keys, table indices, custom/external key objects, unsupported
mixins and float/string grouping still delegate. In 0.5 joins retained the
single-int64, unique-input-key domain; the current 0.7 extension below supersedes
that restriction. Broader many-to-many joins still require their own ordering,
mask, state and performance evidence. Existing class,
storage-allocation and serialization gaps are unchanged. The next acceptance
step remains reproducible whole-workflow measurements and representative held-out
data, rather than counting this domain expansion as completion of the original
90% / 100× objective.

## 0.7 catalog joins and canonical import routing

The current tree integrates shared/named joins on one to eight primitive
integer/boolean keys, the reference callback/cleanup and lazy-cache fixes,
and ten canonical deep-import shims. Unique complete keys qualify under the
existing size/container guards. Linear duplicate groups additionally use a
literal port of NumPy 2.5.5's generic structured index sorter on Astropy 7.2.4
with 64-bit intp; a numeric/SIMD argsort would change tie order. Any complete key
repeated on both sides, unsupported dependency versions and other rejected
state retain reference matching. The [table contract](table.md) and
[parity limits](parity.md) define the exact bounds and remaining obligations.

The integrated differential tests cover integer/indexer order, named-key
preparation, masks/metadata/units, input/callback/cache state and failures.
This is bounded empirical validation, supported by an exact-integer/control-flow
argument; it is not proof over all Python callbacks, allocators, dependency
builds or concurrent mutations. The local deep modules share existing local
classes, without removing strict class/module/serialization gaps or redirecting
imports inside unchanged dependent packages. Current 0.7 performance and
final-wheel release validation require their own evidence; historical 0.6 and
prototype reports retain their original sources and attribution.

## New acquisition and replay leads

The [public workflow catalog](workflow-corpus.md) pins 17 proposed recipes across
11 official tutorial repositories and the Astropy 7.2.4 guide. It records data
versions, live-query/expected-error hazards and the required import adaptation.
No recipe has been replayed yet, and this editorial corpus supplies no
population use-frequency weights. Admission and differential execution are the
next evidence steps before reporting its compatibility or speed fractions.

[ZTF shard research](ztf-data-research.md) identifies an accessible 247.5 MB
Parquet object whose footer reports 18,700,759 raw observations. Complete
acquisition, publisher-MD5/full-SHA validation, decoded list/quality checks and
resource estimates remain required. Those metadata counts are not a new
benchmark result. ZTF magnitude/error payloads are float32: the current grouped
numerical accelerator accepts float64, so preserving original float32 outputs
requires a separately validated implementation rather than silently promoting
the observations and counting that as native coverage. Preserve instrumental
object/filter identity and keep quality filtering explicit. Measure both warm
in-memory computation and I/O-inclusive workflow boundaries when admitted.

The [float32 design audit](float32-design.md) identifies reference intermediate
rounding and reduction-order obligations. A separate Rust draft remains outside
the project and is uncompiled. Casting float64 results is not a substitute for
that validation; no float32 acceleration or new numerical parity is claimed.
