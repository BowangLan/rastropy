# Equivalence obligations for lens predictions

The reference at this boundary is hierArc 1.1.2
[`LensLikelihood.lens_log_likelihood`](https://github.com/sibirrer/hierarc/blob/9642a1206fbaf4ab5780843095850e28ec18375d/hierarc/Likelihood/hierarchy_likelihood.py#L68-L90)
using lenstronomy 1.14.0 and Astropy 7.2.4. The three original NumPy
scalars in order are time-delay distance (Mpc), deflector distance
(Mpc) and a relative distance modulus (mag). The last input matters
even when the chosen likelihood ignores it. The
[adapter](../../../src/rastropy/_lens_predictions.py) calls the original
hyperparameter likelihood with those inputs and the caller's objects.
Each of the other five scopes has its own contract. See the
[distance](../development281/PROOF.md) and [density](../development289/PROOF.md)
obligations.

## Admitted calls

* Enter on the main thread, with the Rust backend enabled. Use standard
  classes and functions from the pinned packages, ordinary instance
  dictionaries, default units and NumPy error handling. The tests cover
  CPython 3.12 on Linux x86-64 using NumPy/SciPy 2.4.6/1.17.1 and
  2.5.5/1.18.1. All timed jobs use the first pair. Require round to
  nearest, masked hardware exceptions and gradual underflow.
* Use exact `LensLikelihood` and flat `CosmoInterp` instances. The
  supported source options are `None` or a plain string-keyed dict.
  `None` creates a new empty dict. The pivot defaults to 0.1. Lens,
  source and pivot must be Python floats or NumPy float64. Require
  0 < lens < source and 0 < pivot, with all three inside the grid.
* The original SciPy linear interpolator, using `numpy.interp` with
  bounds checking, must have ordinary aligned, contiguous, native
  float64 vectors of equal length 2 through 4096. The redshift grid
  starts at zero, ends at or below 12 and has adjacent rounded gaps
  of at least 10⁻¹⁰. Comoving distances are in [0, 10⁹] Mpc. All
  four computed angular distances must be in [10⁻¹⁰, 10⁹] Mpc.
  The [kernel](../../../rust/src/distance_scales.rs) reads the live
  arrays each time. No caller-owned array survives in a cache.
* Malformed calls return to the original Python argument binder.
  Unsupported configurations, non-finite data, zero separations and
  out-of-grid calls use the reference. If other scopes are also active
  their individual guards still apply. Prebound references keep their
  behavior. Method identity changes during the context. Exit restores
  the old binding unless another owner replaced it.

Assume no concurrent mutation, no side effects in attribute access or
interpolation, unmodified implementations, no introspection of private
frames and ordinary valid internal objects. Identity and source checks
detect many changes, but cannot establish these assumptions. Resource
exhaustion, traceback line numbers, profiling hooks, hardware status
flags and the timing of asynchronous interrupts are outside the claim.

## Conditional proofs

[Run the model](prove.py) with the command in the [guide](README.md).
It checks for a satisfiable domain before trying to refute each claim.

1. The [lookup obligations](../development281/prove.py) use the
   partition-point contract. A legal query always has a left knot.
   An interior query has both neighbors. An exact knot returns the
   stored bits. A positive rounded gap implies increasing finite knots.
2. Write `C(z)` for interpolation at z. The flat distances are
   `D(z) = C(z)/(1+z)` and `Dds = (C(s)−C(d))/(1+s)` for deflector d
   and source s. Given deterministic operators on 64-bit inputs,
   replacing repeated lookups with one result per redshift leaves all
   three output bit vectors unchanged. This is a congruence proof.
   It assumes identical per-operation semantics on the two sides.
3. For the four admitted angular distances, real interval enclosures
   keep each subsequent product, delay division and argument of a
   logarithm strictly between 10⁻³⁴ and 10³² before rounding. The
   model permits an outward factor of two at intermediate roundings.
   Thus these operations stay positive and normal. On these values
   `nan_to_num` is an identity. Compute the delay before applying the
   10⁻⁵ floor to either output. The model also gives a counterexample
   for applying the floor to the deflector distance too early.
4. The original and accelerated expressions both evaluate the two
   scalar NumPy logarithms separately. They preserve the two products
   by five and the final subtraction. With identical argument bits and
   the same implementation the original hyperparameter call receives
   identical values. The original code retains responsibility for
   sampling, exceptions, dictionary mutation and return types.

The solver does not verify PyO3, machine code, SciPy interpolation,
NumPy, Python dispatch or the entire sampler. Matching their behavior
under these hypotheses remains an empirical obligation.

## Empirical checks

[Tests](../../../tests/test_lens_predictions.py) compare scalar types,
shapes and bytes at knots, adjacent floats and random interiors.
They vary lengths up through 4097 and edit live arrays. They probe
both sides of the distance fence and clamp, compare warnings and
exceptions, exercise real likelihoods, examine the subsequent random
stream, and check callback identity, mutation and scope restoration.
A separate [buffer suite](../../../tests/test_native_buffers.py) covers
both native array parameters.

The [upstream replay](check_upstream.py) explicitly calls the legacy
`setup()` before each of nine tests in three installed suites. The
[record](upstream.json) includes exception class and normalized message,
warnings and terminal NumPy RNG state. In the wheel, two tests lack
Planck or Pantheon files and both modes raise `FileNotFoundError`.
All nine pass in a temporary copy with the [six pinned files](assets.sha256)
from [the upstream tree](https://github.com/sibirrer/hierarc/tree/9642a1206fbaf4ab5780843095850e28ec18375d/hierarc/Data).
Each scoped configuration exercises three native predictions and eight
delegations. This is a limited downstream sample.

[Independent calculations](science.py) parse the published chains again,
integrate from zero at the two enclosing knots, interpolate using weights,
invert the 2×2 covariance explicitly and sum in extended precision.
The [verification](verify.py) checks file and array hashes, Hubble grid
equality, absolute discrepancies ≤10⁻⁸ Mpc, ≤10⁻¹² mag and ≤10⁻⁹
in log density. These are diagnostic thresholds chosen after inspecting
the data. Within-job parity still requires exact observed agreement.
The grid itself has approximation error. Relative to direct Astropy
distances, the largest relative delay difference was 0.02281%.
The largest absolute log-density difference between gridded and direct
independent calculations was 0.00834. No precision guarantee extends
to an arbitrary model, lens or cosmological parameter fit.

## Machine dependence

The [first runner](https://github.com/BowangLan/rastropy/actions/runs/49960249323)
reproduced the [local triples](local.json), but none of the three
archived stock trace hashes. The [follow-up](https://github.com/BowangLan/rastropy/actions/runs/49960657431)
recorded NumPy's double `log10` implementation. Replicas A and C
produced [identical files](cpu-ac.json). On [runner B](cpu-b.json)
default dispatch used `X86_V4` and matched every timed stock hash.
Disabling `X86_V4,AVX512_ICL` in a fresh interpreter on that runner
selected `baseline(X86_V2)` and reproduced all local triples.

The grids, distances and logarithm arguments agreed. Twelve of 192
logarithms changed, shifting 12 of 96 moduli by at most 3.56 × 10⁻¹⁵
mag. Each profile reproduced stock exactly in the same process.
Cross-machine bit equality and portability of an entire Markov chain
remain open. No benchmark changes the CPU profile to obtain a match.
