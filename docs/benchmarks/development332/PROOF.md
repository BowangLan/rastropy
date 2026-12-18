# What the flux fitting checks establish

## Supported calls and assumptions

Use the [locked packages](../development292/consumer/uv.lock), a release
build on an admitted binary64 CPU, stock functions, ordinary NumPy error
settings and default Minuit options. The fit scope is opt-in. Use a
single synchronous main-thread caller with exclusive access. Do not
install callbacks or modify maps, reference parameters, interpolation
objects or units during the fit. Any changes between fits are visible
because the plan expires whenever the call returns or raises.

The [Python guard](../../../src/rastropy/_gammapy_flux.py) admits one
ordinary Gammapy 2.2 flux point dataset and one spatially and temporally
constant sky model with a power law or an exponential cutoff power law.
The fitted and reference spectra must have disjoint parameter objects.
No priors, penalties or tracing. A one-dimensional energy axis in TeV
must give up to 1,048,576 bins of shape `(n, 1, 1)`. The reference flux
and model must use the same scale in inverse square centimetres, seconds
and TeV. The code checks further bounds on model parameters, energies,
finite predictions and the packed arrays. Outside those checks the
original statistic runs.

In the measured revision, pass a list or Datasets collection.
[The follow-up](https://github.com/BowangLan/rastropy/commit/7bf62faf14b71612e542efd3aea0ade2553d891d)
also admits a bare dataset and uses the same map Quantity as Gammapy
when a chi-square observation or error comes from a masked FITS column.
The implementation preserves the underlying values exposed by that
Quantity. Masked asymmetric errors still use Gammapy. No timing in
this study measures the new FITS case.

## Why the quantities can be reused

The original [prediction](https://github.com/gammapy/gammapy/blob/238150f754406a0520136f44637078d9aef6c405/gammapy/datasets/flux_points.py#L370-L382)
wraps the spectral model in a temporary sky model on each call.
For this domain there is no spatial or temporal factor. The prediction
is the current spectral model evaluated at the unchanged energy
centers. Gammapy still evaluates it at every accepted trial. The
reference spectrum and the observed data have no fitted parameter.
Only the first call can prepare a plan and it must reproduce the entire
statistic array byte for byte before any reuse. That check alone
cannot establish equality on subsequent trials.

For each [statistic](https://github.com/gammapy/gammapy/blob/238150f754406a0520136f44637078d9aef6c405/gammapy/stats/fit_statistics.py#L361-L446)
the returned array is fresh. For Gaussian errors, Rust selects the
positive uncertainty at equality and uses the negative one below
the observation. Missing asymmetric errors use the symmetric error.
Upper limits still use the same SciPy complementary error function.
For profiles the plan copies the original interpolator's knots and
coefficients. Rows using SciPy's all-NaN spline keep the original
result. Gammapy still selects bins and sums in its own order, drives
Minuit, updates parameters and computes the covariance. The first
call includes the original temporary name allocation. Each accepted
subsequent trial also requests a name.

## Proved under mathematical assumptions

[Five solver checks](prove.py) use integers and exact real numbers.
Given the prefix length returned by a partition search on the sorted
interior knots, the selected four knots and three coefficients fit
the row. Strictly positive interval width and the neighboring weak
inequalities imply positive denominators. After clearing these
denominators, the three quadratic basis functions sum to one and their
weighted sum equals two de Boor interpolation stages. These are
polynomial identities even outside the end intervals. For positive
uncertainties the two equivalent comparison directions choose the same
side and changing the sign of the residual preserves its square.

These lemmas do not verify the compiler, Rust slicing implementation,
Python dispatch, memory safety, floating-point rounding or the behavior
of the optimizer. The [kernel](../../../rust/src/flux_stat.rs) mirrors
the order of the [SciPy recurrence](https://github.com/scipy/scipy/blob/v1.18.1/scipy/interpolate/src/__fitpack.cc#L14-L48).
Its knot policy chooses the interval on the right at interior knots
and extends the first and last polynomials. The stored representation
and operation order depend on the package versions.

## Empirical checks and remaining gaps

* [Raw kernel tests](../../../tests/test_flux_statistics.py) cover
  quadratic splines of 3 to 1,024 coefficients, every knot and both
  adjacent floating-point numbers, extrapolation, signed zeros, both
  error directions, malformed shapes, strides and nonfinite arguments.
  [Buffer tests](../../../tests/test_native_buffers.py) check the binding.
* [Fit tests](../../../tests/test_gammapy_flux.py) check repeated calls,
  changed masks, observations and reference spectra, parameters,
  optimizer status, covariance bytes, warnings, exception types and
  messages, binding restoration and refusal of a deliberately wrong kernel.
* The independent [trial audit](audit.py) observes a stock and an
  accelerated execution of the same 107 statements. It inserts the
  same mask selection and NumPy reduction into both runs to capture
  intermediate values before summation. It compared dtype, shape and
  bytes of the parameter vector, full statistic, mask and sum at all
  370 calls including 7,754 bin values. Six calls ran the original
  statistic and 364 used Rust. The [retained digests](audit.json)
  record the equal streams. Re-execution needs the public data. This
  instrumentation is separate from the timed jobs.
* Timed runs compare selected state and aliases, captures, warnings,
  final plots and [normalized products](../development292/products.py)
  within each host. Clocks, generated identifiers, FITS timestamps and
  dependent checksums can differ. We do not claim identical file bytes,
  arbitrary hidden cache state, object allocations, traceback frames,
  concurrent calls, dynamic monkeypatches, changes of floating-point
  mode or failures from resource exhaustion. Other Astropy, SciPy,
  NumPy and Gammapy versions have no native parity claim here.
