# Cosmology compatibility and numerical obligations

`rastropy.cosmology.FlatwCDM` and `FlatLambdaCDM` subclass the reference
Astropy 7.2 classes. Top-level Planck/WMAP realizations use the local
`FlatLambdaCDM` subclass with the reference parameters and copied metadata.
Other cosmology classes remain reference objects. The working-tree public
[`z_at_value`](cosmology-brent.md) has a guarded batched reference-Brent path;
other helper functions retain their reference implementations. The public distance methods retain Astropy's own wrappers,
argument parsing, unit handling and deprecation warnings. Acceleration happens
at the internal line-of-sight distance integral, so the inherited luminosity,
angular-diameter, volume and related calculations can use it as well. The constant-w class retains reference ages and lookback times. The
radiation-aware Lambda-CDM class also accelerates lookback times and a precisely
bounded subset of realization ages, as described below.

## Curved LambdaCDM distances

Use the original `astropy.cosmology.LambdaCDM` and put the same calls
inside `accelerate_curved_distances()`. The example uses a non-flat
model with a nonzero background temperature. Choose physical parameters
for your own analysis.

```python
from astropy.cosmology import LambdaCDM
import numpy as np
import rastropy as rt

model = LambdaCDM(H0=70.0, Om0=0.3, Ode0=0.65, Tcmb0=2.7255)
z = np.linspace(0.0, 6.0, 4096)

def measurements(model, z):
    return model.lookback_time(z), model.comoving_distance(z), model.absorption_distance(z)

original = measurements(model, z)
with rt.capture_dispatch() as calls, rt.accelerate_curved_distances():
    fast = measurements(model, z)
for a, b in zip(original, fast, strict=True):
    assert type(a) is type(b)
    assert getattr(a, "unit", None) == getattr(b, "unit", None)
    assert np.asarray(a).tobytes() == np.asarray(b).tobytes()
print(calls)
```

| Method | What you get | How the scope helps |
|---|---|---|
| `lookback_time(z)` | Time from emission to today, in Gyr | Integrate the inverse expansion rate divided by 1 + z |
| `comoving_distance(z)` | Line-of-sight distance in Mpc | Integrate the inverse expansion rate from zero |
| `absorption_distance(z)` | Dimensionless absorption path | Integrate the inverse expansion rate times (1 + z)² |

Astropy keeps analytic shortcuts, Hubble scales, units and dependent
methods. A call such as `model.luminosity_distance(z)` can use the
same line-of-sight step. Analytic zero-temperature solutions may never
enter this code. A recorded hit refers to the integral that ran.

Pass a contiguous one-dimensional float32 or float64 array, including
FITS byte order, an ordinary unitless `Column` or a plain Quantity in
`astropy.cosmology.units.redshift`. Keep 32 to 8,000,000 elements.
Each value must be zero or in [10⁻⁹, 6]. The bounded calculation supports
a subset of models with no massive neutrinos. One uncertain integration
decision delegates the entire array. Repeated floating-point values can
reuse a previous calculation in the same integral. No result is reused
across calls. For example, an unfiltered negative survey sentinel will
prevent acceleration. Apply quality cuts appropriate to the science.

Run `python -m rastropy --scope curved-distances --audit script.py`
to use this with an unchanged file. Use synchronous calls on the main
thread. Class bindings are visible to other code until the scope exits.
See the [model bounds, numerical assumptions and tests](benchmarks/development366/PROOF.md).
Other builds and unsupported calls stay with Astropy.

The [SDSS comparisons](benchmarks/development366/README.md) show
`lookback_time` and both distances on up to 1,158,118 redshifts.
On the same 324,424 spectra, the full job ran 50.77× as fast with
visual redshifts and 10.66× as fast with pipeline estimates. The
[timing report](benchmarks/development366/REPORT.md) also compares
Astropy with explicit grouping of repeated values.

## Constructing many flat models

A posterior sample can contain thousands of different (H0, Ωm) pairs.
Wrap the whole model loop in one scope. Keep the original Astropy import.

```python
import numpy as np
from astropy.cosmology import FlatLambdaCDM
import rastropy

hubble = np.array([68.2, 69.1, 67.8])
omega_m = np.array([0.310, 0.295, 0.307])
with rastropy.capture_dispatch() as calls, rastropy.accelerate_flat_models():
    models = [FlatLambdaCDM(H0=h, Om0=m) for h, m in zip(hubble, omega_m)]
    matter = [c.Om0 * c.critical_density0 for c in models]
print(matter, calls)
```

The first eligible call checks a model constructed by Astropy. Later
calls use Rust for the density and flatness terms. Each model has
independent metadata, quantity storage and methods bound to that instance.
The original Astropy implementation still supplies its distance methods.
For an existing script run
`uv run python -m rastropy --scope flat-models --audit analysis.py`.
Add `--scope lensing` before the script for the compatible lenstronomy
interpolation loop described below. For models with explicit optional
arguments consider `reuse_density_units()` separately. Combining that
scope with `accelerate_flat_models()` bypasses constructor acceleration.

Acceleration requires the exact Astropy 7.2.4 class, NumPy 2.4.6 or
2.5.5, and only the two required parameters. Use ordinary Python
integers or floats or NumPy float64 scalars. H0 must be between 1 and
200 km/s/Mpc and Om0 between 0 and 2, inclusive. Even an explicit
`Tcmb0=0` delegates, as do unit-bearing inputs and subclasses. The
defaults describe a radiation-free flat model. Use the main thread,
standard dimensionless redshift equivalency and default NumPy error
settings. The temporary constructor binding is process-visible. Other
contexts delegate. Exit restores the previous method unless another
caller replaced it.

Read the [proof obligations and tests](benchmarks/development280/PROOF.md)
and [benchmark protocol](benchmarks/development280/METHOD.md) for the
specific assumptions and controls.

## Lazy Hubble quantities

Across a series of models, `accelerate_hubble_scales()` accelerates the
first read of `h`, `hubble_distance` and `hubble_time` on each model.
It works with the original Astropy FLRW classes. Each property starts
with its own reference calculation to check the numerical scale and
result type. Each model caches only the properties that have been
requested. A second access returns the same object. For many reads
of the same property on one model, Astropy already caches the result.

```python
from astropy.cosmology import FlatLambdaCDM
import rastropy

with rastropy.accelerate_flat_models(), rastropy.accelerate_hubble_scales():
    models = [FlatLambdaCDM(rate, 0.3) for rate in (66.0, 68.0, 70.0)]
    scales = [(m.h, m.hubble_distance, m.hubble_time) for m in models]
print(scales)
```

The Hubble scope also accepts the standard nonflat, constant-w and
evolving-w classes, including models with radiation. The constructor
scope has the narrower domain above. The property checks require
Astropy 7.2.4, NumPy 2.4.6 or 2.5.5, ordinary units and constants,
default NumPy error settings, the standard redshift equivalency and
a read-only scalar float64 H0 in the canonical unit with value in
[1, 200]. The [DESI example](scripts.md#cosmological-distances-from-desi-samples)
uses this interface with `--include-scales`.

## Repeated distance likelihoods

For many predictions from the same distance posterior, use
`accelerate_lensing_kde()` around the query loop. The first call
solves the triangular system for the samples. Each new prediction
reuses the solution if the sample and factor bytes still match.
Rust evaluates the weighted density in sample order. The result is
a fresh one-element NumPy array. The fit stays in lenstronomy and
SciPy. This optional integration adds no dependency to the base install.

For a new Python 3.12 project on Linux x86-64 with Rust installed, run

```sh
uv add --python 3.12 "rastropy @ git+https://github.com/BowangLan/rastropy.git" \
    "lenstronomy==1.14.1" "astropy==7.2.4" "numpy==2.5.5" "scipy==1.18.1"
```

```python
import numpy as np
import rastropy
from lenstronomy.Cosmo.kde_likelihood import KDELikelihood

rng = np.random.default_rng(41)
dd, ddt = rng.normal(size=(2, 10000))
lens = KDELikelihood(950 + 110 * dd, 2500 + 200 * ddt)
with rastropy.capture_dispatch() as calls, rastropy.accelerate_lensing_kde():
    logp = [lens.log_likelihood(d, 2500.0)[0] for d in (900.0, 950.0, 1000.0)]
print(logp, calls)
```

For existing scripts use `uv run python -m rastropy --audit --scope
lensing-kde script.py`. lenstronomy 1.14.0 uses `logLikelihood` and
1.14.1 uses `log_likelihood`. The scope preserves the installed name.
The [observed lens example](../examples/lens_posterior.py) uses the
[1.14.0 environment](benchmarks/development275/consumer/pyproject.toml)
required by the [notebook study](benchmarks/development289/METHOD.md).

Use the main thread, fetch the method within the scope and keep
numerical settings fixed. Edits between calls are supported. Avoid
concurrent writers. Eligibility includes two positional float or
NumPy float64 distances, an ordinary SciPy Gaussian KDE with 128 to
4,194,304 samples and checked NumPy/SciPy builds. The scope retains
at most four solutions and their sample snapshots, up to 128 MiB of
array data in total. Temporary allocations can increase peak memory.
Other calls use lenstronomy. See the
[input limits and parity evidence](benchmarks/development289/PROOF.md).

## Independent proposals in emcee

If the sampler evaluates only the two flat cosmology parameters with
independent time-delay distance likelihoods, wrap `sampler.run_mcmc`
in `with rastropy.accelerate_lens_ensembles():`. The scope handles
the proposal batch together. Use it on its own. See the
[J1206 example and worker options](lens-ensembles.md) and
[limits of the parity checks](benchmarks/development297/PROOF.md).

## Lens predictions during sampling

For hierArc 1.1.2 and lenstronomy 1.14.0, enter
`rastropy.accelerate_lens_predictions()` around the calls to
`LensLikelihood.lens_log_likelihood`. The Rust kernel reads the live
flat grid once per call and reuses the comoving distances. NumPy
computes the two scalar logarithms. The original hyperparameter
likelihood still runs, including random draws and user callbacks.

```python
import rastropy
from astropy.cosmology import FlatLambdaCDM
from hierarc.Likelihood.hierarchy_likelihood import LensLikelihood
from lenstronomy.Cosmo.cosmo_interp import CosmoInterp

grid = CosmoInterp(FlatLambdaCDM(70, 0.3), z_stop=3.0, num_interp=100)
lens = LensLikelihood(0.35, 1.25, likelihood_type="DdtGaussian",
                      ddt_mean=2000.0, ddt_sigma=500.0)
with rastropy.accelerate_lens_predictions():
    logp = lens.lens_log_likelihood(grid)
```

For an existing script use `python -m rastropy --scope lens-predictions
--audit script.py`. Leave Astropy and hierArc imports in place.
The scope requires positive scalar redshifts inside the grid with
the lens in front of the source. Unsupported calls go through hierArc.
See [supported inputs and assumptions](benchmarks/development295/PROOF.md)
and the [observed lens example](../examples/lens_predictions.py).

## Scalar queries on lenstronomy grids

For lenstronomy 1.14.0, `accelerate_lensing_distances()` accelerates
scalar `CosmoInterp.angular_diameter_distance` and
`CosmoInterp.angular_diameter_distance_z1z2` calls. It can be used
independently of the grid construction scope below. Values follow the
interpolated grid. Its approximation error relative to direct Astropy
distances depends on the grid spacing and model. Use the original array
methods for catalog queries that can be batched.

```python
from astropy.cosmology import FlatLambdaCDM
from lenstronomy.Cosmo.cosmo_interp import CosmoInterp
import rastropy

model = FlatLambdaCDM(70.0, 0.3)
with rastropy.accelerate_lensing(), rastropy.accelerate_lensing_distances():
    grid = CosmoInterp(model, z_stop=3.0, num_interp=100)
    source = grid.angular_diameter_distance(2.0)
    between = grid.angular_diameter_distance_z1z2(0.3, 2.0)
print(source, between)
```

This requires zero curvature, an ordinary linear SciPy interpolator
on a strictly increasing float64 grid starting at zero, and scalar
integer, float or NumPy float64 queries inside that grid. The checks
admit 2 to 4,096 knots through redshift 12 with gaps at least 10⁻¹⁰
and nonnegative distances up to 10⁹ Mpc. Arrays, changes to checked methods,
other grid layouts and out-of-range inputs delegate. Use the
[locked consumer](benchmarks/development275/consumer/uv.lock) for
the tested integration.

Both scopes install temporary class attributes. Use the main thread,
avoid concurrent mutation and fetch methods after entry. A separate
context or a foreign thread delegates to the original implementation.
See [the assumptions and tests](benchmarks/development281/PROOF.md).

## Absorption distances and lensing grids

The local `FlatLambdaCDM.absorption_distance(z)` batches independent
QUADPACK integrals in Rust. To keep a library's original Astropy class,
use a temporary scope.

```python
import numpy as np
from astropy.cosmology import FlatLambdaCDM
import rastropy

cosmo = FlatLambdaCDM(70, 0.3)
with rastropy.accelerate_absorption_distance() as calls:
    distances = cosmo.absorption_distance(np.linspace(0, 3, 4096))
print(calls.snapshot())
```

Pass one positional, aligned, native-order, C-contiguous 1D ndarray
of 32 to 4,000,000 float32 or float64 redshifts. Positive zero and
values in [1e-9, 6] are eligible. A refusal anywhere delegates the
entire call. At 4,096 elements a call-local table can reuse results
for identical widened redshifts. The table has 65,536 slots and
checks the full key before reuse.

For time-delay cosmography the optional scope below replaces
lenstronomy's private distance loop during interpolator construction.
Use the [locked Python 3.12 profile](benchmarks/development275/consumer/pyproject.toml)
with lenstronomy 1.14.0 to reproduce this integration.

```python
from lenstronomy.Cosmo.cosmo_interp import CosmoInterp

with rastropy.reuse_density_units(), rastropy.accelerate_lensing() as grids:
    lens = CosmoInterp(cosmo, z_stop=3.0, num_interp=100)
print(grids.snapshot())
```

This retains the original constructor and SciPy interpolator. It integrates
from zero in adjacent steps of [1e-9, 0.25] through redshift 12 at most,
using 16 to 3,999,999 intervals and a Hubble distance of 1,000 to 300,000 Mpc.
Scale each interval before addition. There is no cross-model cache.

Both optimizations require ordinary unmodified flat models, no radiation,
matter density in [0, 1], default error handling and recognized Astropy
7.2.4 and SciPy wheels. Other environments may delegate every call.
The scopes temporarily change a class binding visible to other threads.
Use a fresh instance on the main thread with exclusive access to the
binding. Pre-bound methods bypass the change. Other threads and unrelated
contexts delegate. A later competing edit is preserved on exit.
See the [measurement protocol](benchmarks/development275/METHOD.md).

## Repeated model construction

`rastropy.cosmology.FlatLambdaCDM` reuses one CGS unit conversion per
thread when constructing eligible models. Samplers that already hold
Astropy's original class can opt in for a bounded calculation.

```python
from astropy.cosmology import FlatLambdaCDM
import rastropy

with rastropy.reuse_density_units() as audit:
    models = [FlatLambdaCDM(h0, 0.3) for h0 in range(60, 81)]
print(audit.snapshot())
```

Within `rastropy.capture_dispatch()` the scope labels the first search
as `astropy` and subsequent reuses as `cache`. Changing the registry can
cause delegation. For a derived quantity, the unit reuse count describes
only its conversion step.

This optimization runs in the Python interface of the Rust-backed package.
The scoped form temporarily shadows the inherited `critical_density0`
cached property on the original class. It keeps imported class aliases
and model identity intact. Enter once on the main thread. Only the entering
context and its same-thread copies can reuse the unit while the scope is
active. Overlapping scopes are rejected. Exit restores inheritance even
during an exception. A competing class edit is retained and recorded as
failed restoration. Plain imports leave Astropy untouched.

### Domain and reasoning

The guarded route is specific to Astropy 7.2.4. It requires the exact model
class, a scalar float64 `Quantity` in the standard Hubble parameter unit,
`1 ≤ H0 ≤ 200` after validation, and just the ordinary dimensionless
redshift equivalency. The original constructor and parameter validation
run in full. Other inputs, subclasses, disabled acceleration, other
equivalencies and changed conversion descriptors use the original path.

For fixed unit definitions, constants and equivalencies, the unit of
`3 * H0**2 / (8 * pi * G)` depends only on the units of H0 and G.
This follows from multiplication, integer power and division of units.
Every eligible H0 has the same unit object. Thus the input to
[Astropy's CGS unit search](https://github.com/astropy/astropy/blob/v7.2.4/astropy/units/core.py)
has the same bases, powers and scale. Assuming deterministic selection,
the first search supplies the scaled unit for subsequent calls. Module
bindings and CGS base identities are compared before reuse.

The [density expression](https://github.com/astropy/astropy/blob/v7.2.4/astropy/cosmology/_src/flrw/base.py)
and [Quantity conversion](https://github.com/astropy/astropy/blob/v7.2.4/astropy/units/quantity.py)
retain their arithmetic order. Each model gets a fresh quantity and
normalized unit. The instance cache remains independently mutable.
Only the unit argument above follows algebraically. Exact output bytes,
warning and failure behavior, cache transitions, isolation and cleanup
have [differential tests](../tests/test_density.py). These tests give
empirical evidence within their cases.

Assume a stock installation at import and fixed unit internals. Editing
private unit fields, altering methods in place, concurrent registry edits,
reflection on the temporary descriptor, timing of finalizers, allocation
failures, tracing and the full floating-point environment remain outside
the claim. The scoped count tracks conversion work. It cannot establish
the speed of a full inference calculation. See the
[sampler replay](benchmarks/development264/lensing/README.md) for that test.

## Multidimensional layout correction in 0.12.1

The active 0.12.1 guards accelerate one-dimensional broadcast results. Every
multidimensional cosmology integral delegates to Astropy with the original
arguments. This corrects the earlier C-order versus reference F-order mismatch
for broadcast arrays. The correction applies to low-redshift paths as well as
the new high-redshift extension. Existing route expectations were updated to
require truthful reference dispatch; one-dimensional Rust checks remain.

All 197 tail-module tests pass on the actual Main binary. A separate retained
18-case gate compares Planck18 age, distance and lookback time at low/high
redshifts across C, F and broadcast layouts. Its independent reader verifies all
saved reference/result bits and serialized C/F order. Ownership, writeability,
live broadcast strides and selected state remain captured observations rather
than facts recoverable from NPY headers. The [failed 0.12 evidence](prototypes/zero-tail012/README.md)
and [accepted 0.12.1 evidence](releases/0.12.1/README.md) remain separate.

## Canonical zero-anchor extension in 0.12.1

For one-dimensional arrays with at least 4,096 outputs, the eight exact admitted
Planck/WMAP parameter sets support zero-anchored age, lookback and comoving
distance integrals through redshift 6. Both endpoints must be finite in
`[0, 6]`, and every interval with an endpoint above 4 must have its other endpoint
at zero. Generic high-redshift intervals and other physical parameter sets use
the reference implementation. Original private native entries retain their
previous `[0, 4]` domains and specified failures.

The existing `[0, 4]` fit and per-row arithmetic remain unchanged. A second
per-call fit uses `t = 2 * (z - 4)` and one `0.5` Jacobian for the `[4, 6]` tail.
The implementation adds that tail to the shared prefix only after separate
finite/positive checks. Fit failure or an invalid tail declines the entire
public call. Scalar age(0) is evaluated afresh only after successful native
admission. There is no persistent result or polynomial cache.

The substitution is a real-arithmetic identity. Uniform approximation and
floating point bounds remain proof obligations; agreement with Astropy is
empirical under the declared `2e-11` relative and `2e-8` absolute Mpc/Gyr budget.
Independent Main readback covers 617,244 public values and separate probes,
550,212 exact old-low bit comparisons, and 1,234,488 private-build control bits.
It includes all 105,783 original SDSS DR7 rows, including 1,248 above redshift 4.
The early realization-key read assumes ordinary immutable Astropy parameter
fields; arbitrary descriptor side effects and concurrent mutation are not
proved equivalent. Hidden state, trapping/FENV behavior, every compiler/platform,
non-AVX2 hardware and the declared minimum Rust version remain unproved.

## FlatwCDM supported native domain

All these conditions must hold for the native kernel to run:

* The object's exact class is `rastropy.cosmology.FlatwCDM`, rather than a user
  subclass whose equations might differ.
* `Tcmb0 == 0 K`, `0.1 <= Om0 <= 1`, and `-1.5 <= w0 <= -0.3`. Other construction
  parameters and their validation remain Astropy's responsibility.
* Broadcast results are one-dimensional; each endpoint is finite, real, and in `[0, 4]`.
* At least 32 output elements are requested. Scalar and small calls use Astropy.
* Inputs have integer or floating dtypes and are not masked arrays.

Inputs may be noncontiguous, multidimensional or redshift quantities. Broadcasting
is performed before flattening into contiguous float64 native input arrays. The
native kernel returns new storage and never changes the inputs or cosmology's
parameters. Empty arrays and invalid types are passed back to the reference,
including its specified failures. The same applies to NaN, infinity, negative
redshifts, values just beyond the domain, massive neutrinos with nonzero
background temperature, and custom subclasses.

The backend context and `RASTROPY_DISABLE_ACCELERATION` can force the reference
implementation. Dispatch auditing identifies `rust` versus `astropy` execution.
This is particularly useful when evaluating how much of an actual workload is
accelerated.

## Algorithm and accuracy contract

For the flat, radiation-free constant-w model, the defining dimensionless
integral is

```
I = integral[z1,z2] dz / sqrt(Om0*(1+z)^3 + (1-Om0)*(1+z)^(3*(1+w0)))
```

Set `t = log(1+z)`. The native Rust routine evaluates a fixed 48-node
Gauss-Legendre rule over the resulting interval, with the Jacobian `exp(t)`.
Nodes and weights are obtained from SciPy once at import. There is no
interpolation table, result cache, approximation of the physical model, or
substitution of one cosmology for another. Integrating endpoint intervals directly
avoids subtraction of two large distance values when redshifts are close.

The empirical differential-test tolerance is `rtol=2e-11, atol=2e-8 Mpc` for
line-of-sight distances. For derived observables, the absolute tolerance
is expressed in the observable's output unit; the relative tolerance is 6e-11 for
cubic comoving volumes and 2e-11 for the remaining tested observables. Tests also enforce output units,
shape, dtype, zero distance, monotonicity, distance duality, and the derivative
`dD_C/dz = D_H/E(z)`. This is floating point tolerance parity; it does not promise
bitwise identical sums or formally proven equivalence over all real values.

## What is established and what remains open

The change of variables and the integrand's algebra follow from the model's
defining integral. Fixed-order quadrature does **not** constitute an analytical
evaluation of that integral. The randomized tests, parameter-box corners,
redshift boundaries, and comparisons with Astropy's adaptive integration are
empirical evidence. They do not prove a global worst-case error bound. A rigorous
quadrature remainder bound over the full parameter box, directed-rounding error
analysis, and exhaustive representable-input equivalence are unresolved proof
obligations. The threshold of 32 is a dispatch choice, rather than evidence of a
speed advantage at every size or on every CPU.

Fallback calls execute Astropy's numerical method. This gives a much stronger
compatibility basis than independent reimplementation, but it is still tied to
the declared Astropy version range. Tests check errors and warning categories and
messages for representative unsupported inputs; they are not a proof for every
possible Python object.

The accelerated object is a subclass, so exact class identity and pickle bytes
necessarily differ. Its printable class name and parameters match Astropy's. Value equality and
physical equivalence with the reference FlatwCDM class are supported explicitly;
custom subclasses retain Astropy's own comparison rules.
Registering a new class under Astropy's unqualified `FlatwCDM` registry key would
replace reference deserialization globally, so Rastropy deliberately avoids that.
Mapping format with a class object and pickle preserve the accelerated class;
YAML uses a separate `rastropy.cosmology.FlatwCDM` tag. Serialized formats that
store only the unqualified class name can resolve to Astropy's reference class,
retaining physical values but losing acceleration. New formats, custom
serialization registries, and Astropy's private internal API stability need
separate validation.

## Reference integration discrepancies

Astropy uses SciPy adaptive integration with default error tolerances. Its values
can differ observably from a tighter numerical integral. During randomized
differential validation we found these concrete cases:

* `Om0=0.05, w0=-2, z=16.066512317793066`: Astropy gives
  `23458.375623198077 Mpc` at `H0=70`, while tightened SciPy integration and
  48/96-node transformed quadrature agree near `23458.37671831532 Mpc`. This
  regime is excluded from acceleration; reference results are preserved exactly.
* A seeded scan of 400 models and 128 redshifts per model in the remaining box
  found a maximum relative reference difference of about `1.28e-9` at
  `Om0=0.6411558203936327, w0=-1.4131309599327628, z=16.760402969859403`.

A further 200-model by 128-redshift scan over `[0,6]` found a maximum
relative discrepancy of about `1.61e-11`, leaving little margin against a
`2e-11` contract. The implemented native domain therefore conservatively limits
redshifts to `[0,4]`; all higher redshifts take the reference path. Both reported
high-redshift discrepancy cases are explicit bitwise-equal fallback regression
tests. A separate tighter-integration oracle test checks the native quadrature
independently. Seeded scans are empirical evidence, not a global error guarantee,
and previously unseen integrator discrepancies remain possible.

The final seeded 200-model by 128-redshift scan in `[0,4]` found a maximum
relative reference difference of about `8.58e-13` at
`Om0=0.3, w0=-1.5, z=3.9111017750691417`, below the empirical distance contract.

### Reproduce the exploratory scans

The scan generation is committed in [`scan_cosmology.py`](scan_cosmology.py).
Each scan starts a fresh NumPy `default_rng(209817)`, draws `Om0` and `w0` in
that order even when the first nine models are replaced by corners, then draws
128 redshifts per model. The original model counts were 400 for the `[0,20]`
scan and 200 each for `[0,6]` and `[0,4]`. The reported maxima above are
exploratory observations from those development commands; their original JSON
artifacts were not archived. The script reconstructs those inputs and records
its current environment and binary/lockfile hashes in a new JSON artifact:

```sh
uv run python docs/scan_cosmology.py --preset all --output cosmology-scan.json
```

The broader presets explicitly call the private Rust candidate integrator;
they must not be interpreted as current public dispatch tests, because the
public wrapper delegates `z>4` to Astropy. The script's metric divides absolute
distance discrepancy by `max(abs(reference_distance), 1 Mpc)`, matching the
original scan commands. Reproduction may produce different low-order digits
with different binaries, mathematical libraries, or dependency versions. No
fresh scan result is claimed merely by committing this reproducer. Run it
outside timed throughput benchmarking to avoid CPU contention.

A fresh replay of all three presets is archived in
[cosmology-scan.json](benchmarks/cosmology-scan.json). It contains the exact
seed, generator order, domains, worst cases and environment hashes. The recorded
maxima reproduce the exploratory observations above. The `[0,4]` preset tests
25,600 points in the selected public native parameter box; broader presets
probe private candidate quadrature and do not expand the public fast domain.


## Radiation-aware FlatLambdaCDM

`FlatLambdaCDM` has an additional Rust integral for flat Lambda-CDM models with
radiation and massless or massive neutrinos. This uses the reference physical
model, including Astropy's existing analytical neutrino-density approximation;
it does not remove neutrinos or replace radiation with a matter-only model.
The defining inverse expansion function is

```
1/E(z) = 1/sqrt((1+z)^3 * (Or(z)*(1+z) + Om0) + Ode0)
```

For massless neutrinos, `Or = Ogamma0 + Onu0`, including fractional `Neff` below
one neutrino species. For massive neutrinos, the Rust implementation reproduces
the Komatsu fitting expression and constants used by the installed Astropy
7.2 FLRW implementation: `0.22710731766`, `0.3173`, `1.83`, and the deliberately
rounded inverse exponent `0.54644808743`. Computing the last constant as `1/1.83`
would introduce a model discrepancy, so the reference constant is retained.
Astropy computes and validates density coefficients and dimensionless neutrino
masses; Rust integrates those same quantities.

Distance integration uses the same `t=log(1+z)` substitution and 48-node
Gauss-Legendre rule. Lookback time integrates `dt/E(z)` rather than the distance
integrand `exp(t)*dt/E(z)`. Output scaling uses Astropy's own Hubble distance or
Hubble time. No data-dependent interpolation grid or persistent output cache is
used. The numerical contract is the same empirical `rtol=2e-11` and `atol=2e-8`
in each observable's output unit, with `rtol=6e-11` for cubic comoving volumes.
These tolerances are tested, not globally proved.

### Additional native domain

* Exact class `rastropy.cosmology.FlatLambdaCDM`, at least 32 one-dimensional broadcast outputs,
  finite real redshifts in `[0,4]`, integer or floating input dtypes, no masked
  arrays. Input units, broadcasting and invalid argument handling retain the
  reference parsing and fallback behavior.
* `0.1 <= Om0 <= 1`, `0 <= Ode0 <= 1`, `50 <= H0 <= 100 km/(s Mpc)`,
  `1 <= Tcmb0 <= 4 K`, `0 <= Neff <= 6`, and each neutrino mass in `[0,2] eV`.
* Standard NumPy floating point warning settings. Customized warning/raise
  settings delegate to Astropy because Rust does not implement NumPy's
  configurable intermediate-arithmetic warning policy. This rule also applies
  to the constant-w accelerator.

Models with `Tcmb0=0` retain Astropy's existing hypergeometric, de Sitter or
Einstein-de Sitter distance and age optimizations. Replacing those analytical
paths with fixed quadrature would not establish a useful acceleration and is
therefore avoided. Scalars, tiny arrays, out-of-domain parameters, custom
subclasses, NaNs, infinities and invalid quantities retain reference behavior.
Boundary and fallback tests compare outputs and specified errors/warnings.

### Realizations, defaults and object identity

The top-level exports `rastropy.cosmology.Planck18`, other Planck versions, and
WMAP versions are independently constructed accelerated instances with the same
parameters, name and copied metadata as their Astropy counterparts. Their
value equality and physical-equivalence comparisons with reference instances
are supported. `clone()` retains the local subclass, while `to_nonflat=True`
retains Astropy's reference nonflat behavior. Mapping, pickle and YAML
roundtrips are tested; YAML uses its own Rastropy tag without replacing
Astropy's unqualified class registry entries.

The instances have different Python identity and class identity from Astropy's
realizations. Deep imports through `rastropy.cosmology.realizations` still refer
to the original Astropy module and objects. Astropy's default-cosmology state and
name lookup registry remain unchanged: setting the default to `"Planck18"`
returns the reference realization. Such paths are compatible reference execution
and must not be counted as native acceleration.

### Carefully limited age acceleration

For exact physical parameter tuples of the eight bundled Planck/WMAP
realizations, vector ages in the native redshift domain use
`age(z) = age(0) - lookback_time(z)`. `age(0)` is calculated once per call by
Astropy's scalar integrator; lookback times use Rust. The anchor is not cached
on the object. Dispatch auditing marks the age operation as Rust with the reason
`Astropy scalar age(0) anchor`, so throughput measurements include the scalar
reference work. Name and metadata changes do not alter this physical domain.
Changing physical parameters through `clone` normally removes the age fast path
unless the resulting tuple exactly matches another validated realization.

General Lambda-CDM ages remain reference integration. This restriction is
necessary for observable parity: an exploratory 25-model comparison using seed
`2026120603` found about `1.23e-8` relative disagreement between the age identity
and Astropy's direct age integration for one otherwise valid model near `z=4`.
The concrete parameter tuple is committed as a reference-fallback regression
test. Physical correctness of the age identity does not imply bitwise or tighter
numerical agreement with the reference's separate adaptive integrations.

Differential tests cover all bundled realizations, fractional/massless/massive
neutrino models, random physical parameters, shape/dtype/units, inverse redshift
intervals, native dispatch, scalar and parameter-domain fallbacks, registry state,
serialization and distance/time derivative identities. A formal uniform
quadrature error bound, all representable values, arbitrary mutated private
state, and future Astropy internal API changes remain open proof obligations.


## Per-call polynomial integrals in 0.10.0

The 0.10.0 implementation introduced a second algorithm for the eight bundled
Planck/WMAP physical parameter tuples. The isolated wheel passes 5,707 Python
tests and 68 subtests; its native source passes 50 Rust tests, strict Clippy and
rustfmt. The editable build matches the validated wheel's native bytes; its
complete workspace suite also passes the same 5,707 tests and 68 subtests.
All existing public guards still apply. Selection additionally
requires at least 4,096 broadcast outputs and an exact seven-binary64 physical
key; signed zero is distinguished by its bits. Names and metadata do not select
the algorithm. Other models and smaller arrays keep the existing integral path.

Each eligible call samples the actual radiation/neutrino integrand at 49
Chebyshev nodes, forms degree-48 coefficients with compensated summation, and
integrates the polynomial using a paired Clenshaw recurrence. There is no
persistent interpolation table or result cache. Integrating the divided
difference directly avoids subtracting two nearly equal antiderivative values.
Equal endpoints return positive zero. Subnormal endpoints or widths and widths
at most `64*eps*max(1, abs(z1), abs(z2))` use the original quadrature expression;
a nonfinite or wrong-sign polynomial result also falls back per row. The scalar
Astropy age anchor, Quantity construction and public dispatch events are retained.

The polynomial integration identity holds in exact arithmetic. Neither that
identity nor the finite empirical checks prove a uniform approximation and
roundoff bound over every representable endpoint. The
[physical validation archive](prototypes/chebyshev-cosmology39/README.md)
records 222 checks, including 144 numerical comparisons over 3,014,688 elements;
repeated grids and controls are not independent observations. The separate
[timing archive](benchmarks/chebyshev-cosmology43/README.md) retains raw paired
measurements and an independent statistics audit. Both medium cases failed the
predeclared A/A stability screen, so their descriptive ratios provide no
qualified speedup or workflow vote. Large and super timing cases remain unrun.

The identity can be checked separately from the physical approximation. Write
`p(x) = sum(c[k] * T[k](x))`, with `x = z/2 - 1`. Its antiderivative uses
`integral(T[0]) = T[1]`, `integral(T[1]) = T[2]/4` and, for `k >= 2`,
`integral(T[k]) = T[k+1]/(2*(k+1)) - T[k-1]/(2*(k-1))`, up to a constant.
Set `u = min(z1,z2)/2 - 1` and `v = max(z1,z2)/2 - 1`.
If `B[k](x) = a[k] + 2*x*B[k+1](x) - B[k+2](x)` is the Clenshaw recurrence
for these antiderivative coefficients, `D[k] = (B[k](v)-B[k](u))/(v-u)` satisfies
`D[k] = 2*v*D[k+1] + 2*B[k+1](u) - D[k+2]`. Hence the integral in redshift
is `(z2-z1) * (B[1](u) + v*D[1] - D[2])`. This follows by subtracting the
two recurrences algebraically; the implementation evaluates the resulting
recurrence without that subtraction. Endpoint sorting and the signed width
handle reversed intervals. This manual exact-arithmetic argument does not bound
the fitted integrand error or the rounding error of the compiled recurrence.

The integrated implementation is tested through ordinary package dispatch,
including threshold neighbors, eight realization keys, signed-zero key rejection,
reverse/equal/tiny intervals, redshift and dimensionless quantities, broadcasting,
strided inputs, failure matching, input bytes and selected state restoration.
These checks remain empirical. Full process state, floating-point environment,
resource-exhaustion equivalence, every Python observer and other platforms or
dependency versions remain unresolved. The current execution status is recorded
in [the evidence ledger](workflow-replay/execution-status.json).

## Shared endpoints and SIMD in 0.11.0

The historical accepted 0.11.0 workspace build retained its public guards, physical
keys, polynomial degree and scalar age anchor. Each call prepares the common
zero-endpoint recurrence once. Eligible four-row blocks use runtime-guarded
AVX2 multiply/add/subtract operations; other blocks and scalar remainders retain
scalar processing. Input/output ordering and existing per-row fallbacks remain.
No polynomial or result persists between calls.

The source argument is conditional: a zero minimum endpoint gives exactly
`u = -1`, so each original `A[k]` recurrence has the same binary64 operands in
every row. Hoisting it preserves each rounded value if rounding and denormal
controls remain stable. Storing `round(2*A[k])` preserves the original rounded
multiplication operand. Each vector lane then follows the original separate
multiply/add/subtract grouping without cross-lane reduction. Induction over the
recurrence gives matching candidate bits under those arithmetic and compiler
assumptions. This establishes a conditional operation-graph argument between
the two Rastropy evaluators; it does not prove agreement with Astropy's adaptive
integrator over every input.

The actual private and editable binaries were inspected independently. Both
vector functions contain 51 packed multiplies, 51 adds and 48 subtracts, with
no FMA or reciprocal approximation instructions. The installed editable binary
has its own complete 5,746-test/68-subtest pass and independent report readback.
All four public calls on the original and selected SDSS catalog match the
accepted 0.10 output files bit for bit. Each of two separate probes executes
26,133 vector blocks and three scalar rows; these are probe counts rather than
instrumentation of public calls. See the [0.11 evidence](releases/0.11.0/README.md).

The [private 100,000-row distance experiment](benchmarks/production-cosmology011-56/README.md)
qualifies at 145.96× with a paired-bootstrap 95% interval of 140.29–149.08× and
a passing A/A screen. Its 120 balanced rounds were fixed before execution.
That synthetic-case measurement belongs to the private binary; it is not a
timing of the separately rebuilt editable binary or a whole-project vote.
The original SDSS catalog still falls back because 1,248 redshifts exceed four.

Moving arithmetic before rows and evaluating lanes together changes execution
order. FENV/errno, traps, signaling-NaN payloads, arbitrary observers, concurrent
foreign changes, all compiler/hardware combinations and a uniform approximation
error bound remain unresolved. Actual non-AVX2 hardware and the declared minimum
Rust version have not been executed separately. The empirical gates and manual
argument do not establish full-domain or hidden-state equivalence.

## Observed Main 0.13 SDSS benchmark

The [fresh 0.13 benchmark](benchmarks/sdss-main013-117/README.md) retains all
105,783 original SDSS DR7 quasar redshifts, including the 1,248 above four.
Consecutive public `Planck18.age(z)` and `comoving_distance(z)` calls on resident
input measured 1,200.99× against Astropy, with paired 95% interval
1,129.53–1,337.94×. Its A/A interval [0.96847, 1.04374] passes the declared screen.

The independent NumPy49 implementation of the same fitting/recurrence algorithm
already measures 522.69× against Astropy; Rust's additional ratio is 2.30×.
Coefficient fitting, the scalar age-zero anchor, conversion, allocation and
units are included per call. Input I/O and model construction are excluded.
An independent stored-output and statistics reader verifies the numerical
budgets and all 24 paired rounds. Live value-view flags and selected state are
producer observations; Quantity ownership graphs and full hidden state are
not proved. This result belongs to the recorded 0.13 source/native binary and
qualifies one component case, with zero whole-project or population votes.
