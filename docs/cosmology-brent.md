# Guarded public cosmology inversion

The working-tree `rastropy.cosmology.z_at_value` retains Astropy's signature,
defaults and scalar-Brent algorithm, while batching independent lanes for
ordinary canonical Planck/WMAP methods. It delegates unsupported inputs to the
original Astropy function. This is separate from the explicit bisection helper
[`z_at_value_batch`](cosmology-inverse.md), whose default upper bound is 4.

```python
import numpy as np
from rastropy.cosmology import Planck18, z_at_value

distances = Planck18.luminosity_distance(np.linspace(0.1, 3.8, 100_000))
redshifts = z_at_value(Planck18.luminosity_distance, distances)
```

The public default remains `zmax=1000`. Original endpoints are evaluated using
the reference scalar path. The solver starts with SciPy's `(0, 1)` bracket,
preserves its expansion, penalties, parabolic/golden steps, stopping condition,
and per-lane iteration/evaluation counts. It does not replace minimization with
a mathematical root solver. The private core includes SciPy's BSD license.

Acceleration requires all of the following:

- One of the eight canonical Rastropy or original Astropy Planck/WMAP objects, with
  unmodified public/private forward hooks, scalar inverse callbacks and
  physically matching parameters. Arbitrary clones and subclasses fall back.
- A one-dimensional native float64 `Quantity` with at least 32 values and no
  dtype metadata. Read-only and strided target storage is supported.
- A scalar upper bound of 4, 6 or 1000; the existing guarded control domain
  requires `zmin >= 1e-8` and `1e-8 <= ztol <= 1e-4`. Default Brent, `maxfun=500`,
  no explicit bracket and `verbose=False` are required.
- Roots strictly inside `(1e-6, 3.99)` for `zmax=4`, or `(1e-6, 5.99)` for the
  other admitted upper bounds, and away from the original lower bound.
- Ordinary direct linear unit conversion with scale in `[1e-12, 1e12]`, the
  default NumPy floating-error policy, and the audited dependency versions and
  source/callable bindings. User unit-equivalency callbacks use the reference.

Supported forward methods are comoving and luminosity distance, age, lookback
time, distance modulus and flat comoving volume. Unsupported shapes, errors,
warnings, modified hooks, unsuccessful solves and boundary results cause a
whole-call reference fallback. Tentative warnings are recorded and discarded;
the original function then runs under the caller's original warning filters.
Reference failure text, warning sequence and callback order are tested on
representative rejected inputs. This is not a proof for arbitrary Python state.

Forward calls through redshift 6 use the existing guarded native integrals.
Bracket expansion can ask for higher redshifts even when a solution is below 4.
These excursions use actual scalar reference calls, memoized by exact float64
query bits across all solver evaluations and chunks of one public call. The
maximum number of distinct scalar excursion queries is
`scalar_query_budget(rows) = min(4096, max(16, ceil(rows / 128)))`. This limit
excludes the four scalar threshold/search-endpoint calls and the scalar age
anchors used by forward evaluations. A trajectory that would exceed the limit
declines before making its new scalar queries and falls back. The memo is
discarded when the public call completes or the trial declines; there is no
persistent result or coefficient cache and no extrapolation outside the native
fit. Skipping repeated queries assumes the admitted canonical forward method is
pure with respect to those evaluations; it does not preserve arbitrary callback,
warning or mutable-state effects. The limit bounds work and memo storage, not
speed or numerical error. Small input batches can also use reference forward
evaluations when their shape does not meet native thresholds.

The implementation solves at most 65,536 lanes at once, merging a final tail
shorter than 4,096 rows. This bounds solver workspace at 69,631 rows while
retaining every target in order. Inputs and returned arrays remain O(N); this
is not a guarantee that an arbitrarily large array fits available memory.

## Equivalence and proof obligations

For identical pure lane objectives, differential tests compare the private
Brent core's `x`, `fun`, `nit`, `nfev` and `success` exactly against scalar SciPy.
The tests cover multiple brackets, heterogeneous stopping times, penalties,
flat and asymmetric objectives, iteration limits and domain rejection. These
are empirical floating-point checks. The real-arithmetic lane decomposition
assumes independent pure objectives; it does not certify every representable
input or floating environment.

Canonical forward integrals have their own
[numerical contract](cosmology.md). An identical minimizer can take different
branches when these approximate forward values differ from scalar quadrature.
The public inverse comparison budget is
`abs(result-reference) <= 2e-10 + 2e-8*abs(reference)` in redshift. Tests separately
check numerical results, units, dtype/storage, fresh output, input preservation,
default and high-redshift cases, and rejected-input warnings/failures. Uniform
forward/inverse error bounds and exhaustive branch equivalence remain open.

The audited solver sources are Astropy 7.2.4 and SciPy 1.18.1 with NumPy 2.5.5
on CPython 3.12.16/Linux/little-endian. Initial code is checked against compiled
installed sources, then live aliases, code/defaults and forward hooks are
checked on admission. This does not audit every transitive NumPy operation,
unit implementation, hardware floating status or mutable descriptor. Installed
files and ordinary module objects are assumed immutable; concurrent mutation,
arbitrary reflection/serialization and every platform remain unproved.
The wrapper is a different function object, with reference metadata and a
`__wrapped__` link. Astropy's own function and registry are not replaced.

For an original Astropy canonical object, scalar threshold, endpoint and
above-fit calls stay on that original method. Vector calls use a private exact
Rastropy evaluator allocated without constructor or copy hooks. Its dictionary
is a shallow copy of the admitted counterpart; ordinary cache writes stay
private. Tests compare complete original and auxiliary model dictionaries,
including cold hubble caches, and exact fallback callback traces. Shared
parameter/neutrino/metadata fields are read-only in the audited methods;
arbitrary library-global state and concurrent mutation remain outside that
empirical isolation result.

## Workloads and measurement boundary

The official array-age example and Bilby's posterior-distance conversion
motivate these operations; [pinned source links](workflow-evidence/inverse-cosmology-public-code-2026-12-09.md)
document the calls. They do not establish a population frequency. The
unchanged Bilby installation imports Astropy and receives no automatic Rastropy
dispatch. `Distance.compute_z` likewise remains the reference route. In
particular, the official million-distance-modulus interpolation recipe is not
a million independent inverse solves.

Benchmark cases `cosmology_inverse_brent_luminosity` and
`cosmology_inverse_brent_age` compare the full public calls on identical
resident target quantities using the corresponding Rastropy forward model.
`cosmology_inverse_brent_original_luminosity` and
`cosmology_inverse_brent_original_age` pass the same exact original Astropy
Planck18 bound method to both public inverse APIs. All four cases accept an
observed HDU1 `z` catalog through `--catalog-fits`, preserving every row, its
precision and its order. The inverse targets are reference Planck18 quantities
derived outside the clock from those observed redshifts. They are not observed
distance or age measurements. See the [SDSS preparation and validation
boundary](sdss-dr7-quasar-benchmarks.md#full-row-input-for-inverse-validation).

The original defaults, numerical budget, input hashes, source/runtime identities
and zero project/population votes are recorded. Generated medium, large and
super cases retain 100,000/1,000,000/10,000,000 targets; observed catalogs use
their actual row count without selection or replication. The costly scalar
baseline requires explicit resource admission. A timeout or a partial journal
does not qualify a speed result.

Use `--events-dir` with the benchmark runner to preserve gate/warmup events,
round order and raw completed samples outside the measurement clocks. Journals
are exclusively created, flushed between calls, and retained on worker timeout.
Only a completed, identity-matching worker can produce a passing result.

`--parity-artifacts-dir` optionally saves complete reference/candidate/control
gate outputs as content-addressed NPY files without pickle. The numeric values,
dtype and shape can be checked independently. Live ownership, strides, flags
and alias observations remain producer records. Current artifact support covers
ordinary numeric arrays/quantities, scalars and nested tuple/list/string-key
dictionary outputs; unsupported types fail clearly rather than being pickled.
Manifests bind case, tier, seed, fixture identity, roles, warnings, comparison
budgets and source/runtime/input identities. The coordinator verifies those
bindings and the referenced blob contents.

`--gate-only` runs the complete reference/candidate correctness gate without
warmups or timed samples. It returns `status="validated"` and
`performance_measured=false`; no speed, A/A or timing claims are accepted in
that result. This permits full observed-catalog output validation without
pretending one correctness pass supplies a reliable performance distribution.

The [earlier development report](benchmarks/development195/REPORT.md) records
results for its pinned source. Those results do not qualify the current
memoized route. The [development196 report](benchmarks/development196/REPORT.md)
records the current source, validation outcomes and a separately completed
unadapted public-call correctness gate on every original SDSS catalog row.
It retains the historical timeout and the correctness-only unique-target scalar
adaptation separately. The completed gate supplies correctness evidence for
the observed luminosity-distance case; it does not qualify a performance result
or population coverage.
