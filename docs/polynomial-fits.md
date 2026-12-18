# Polynomial continuum fits

When a spectrum is fitted with a one-dimensional polynomial,
`rastropy.accelerate_polynomial_fits()` can construct the Jacobian in
one Rust pass. The Jacobian gives the derivative of the fitted signal
with respect to each coefficient at every sample. Astropy and SciPy
still perform the optimization, parameter updates and error estimation.

```python
import numpy as np
from astropy.modeling import fitting, models
import rastropy

wavelength = np.linspace(500.0, 510.0, 4096)
x = (wavelength - 505.0) / 5.0
flux = 1.0 - 0.02 * x + 0.003 * np.sin(200.0 * x)
fitter = fitting.TRFLSQFitter()
with rastropy.accelerate_polynomial_fits() as scope:
    trend = fitter(models.Chebyshev1D(3), x, flux)
residual = flux - trend(x)
print(scope.matrices, scope.weighted, scope.restored)
```

Astropy can issue a warning that a linear model may be fitted more
efficiently with a linear fitter. The scope preserves the requested
algorithm. For new analyses, also consider
[LinearLSQFitter](https://docs.astropy.org/en/stable/modeling/fitting.html).
It has different numerical and diagnostic behavior.

The same scope can surround existing calls to
[Specutils fit_generic_continuum](https://docs.astropy.org/projects/specutils/en/latest/api/specutils.fitting.fit_generic_continuum.html).
Use module imports and fitter instances as usual. An earlier alias of
the private derivative wrapper itself bypasses the scope.

## Evaluating a model and fitting a linear trend

Set `models=True` to also accelerate direct model evaluation and
`fit_deriv`. The same scope can then help `LinearLSQFitter`. Astropy
still prepares and maps coordinates, and the least-squares solver
retains the original weights, constraints, numerical routine and diagnostics.

```python
import numpy as np
import rastropy
from astropy.modeling import fitting, models

x = np.linspace(-1.0, 1.0, 32_768)
flux = np.cos(x) + 0.03 * x
with rastropy.accelerate_polynomial_fits(models=True) as scope:
    trend = fitting.LinearLSQFitter()(models.Chebyshev1D(3), x, flux)
    residual = flux - trend(x)
print(scope.bases, scope.evaluations, scope.restored)
```

The additional paths accept one-dimensional contiguous native float64
coordinates of magnitude at most 10⁶. Model values require 256 through
2²⁵ coordinates. A basis has the same minimum and at most 2²⁵ total
entries. Degrees 1 through 16 are supported for `Polynomial1D`,
`Chebyshev1D`, `Legendre1D` and `Hermite1D`. The original callbacks
handle ineligible inputs. The option is off by default. See the
[exact restrictions](benchmarks/development316/PROOF.md) and
[measurements on observed spectra](benchmarks/development316/README.md).

## Supported nonlinear Jacobians

* The measured platform is Linux x86-64, Astropy 7.2.4, NumPy 2.5.5 and
  binary64 round-to-nearest arithmetic with default NumPy error handling.
* Use one ordinary `Chebyshev1D`, `Polynomial1D`, `Legendre1D` or
  `Hermite1D` of degree 1 through 16, without fixed or tied parameters.
  The non-linear fitter must request the analytical Jacobian and must
  already have synchronized and cached the constraint flags. The private
  wrapper accepts the five positional arguments used by the fitters and
  optional `fit_param_indices=None`.
* At the Jacobian boundary the coordinates, response, parameters and any
  weight vector must be aligned contiguous native float64 ndarrays with
  matching lengths and no dtype metadata. At least 256 samples and at
  most 33,554,432 Jacobian entries are eligible. Coordinates and weights
  may be either signed zero or finite with absolute value from 10⁻¹⁶ to
  10⁶ inclusive. Upstream unit stripping and filtering remain Astropy's
  responsibility. Unsupported calls execute the original wrapper.
* Enter once on the main thread in a synchronous region. A temporary
  static method is visible to other contexts, which normally delegate.
  An active copied context on the main thread can inherit acceleration.
  Exiting restores the original descriptor, also on an exception.
  Concurrent changes to models, arrays, bindings or NumPy settings are
  unsupported. If another owner replaces the descriptor, the scope leaves
  the replacement alone and reports restoration failure. Use
  `rastropy.use_backend("astropy")` inside the scope to force delegation.

## Why the matrix agrees

For these exact [Astropy polynomial classes](https://github.com/astropy/astropy/blob/v7.2.4/astropy/modeling/polynomial.py)
the derivative is independent of the coefficient values. Let a column
entry be `v[j]` at coordinate `x`. All four families start at one.
The next value is `x` except for Hermite, which starts with `2*x`.
The [Rust kernel](../rust/src/polynomial.rs) takes precisely these steps
from column two onward, with each arithmetic operation rounded separately.

| Model | Next column |
|---|---|
| Chebyshev | `v[j-1]*(2*x) - v[j-2]` |
| Polynomial | `v[j-1]*x` |
| Legendre | `(v[j-1]*x*(2*j-1) - v[j-2]*(j-1))/j` |
| Hermite | `(2*x)*v[j-1] - (2*(j-1))*v[j-2]` |

For each coordinate, equality of the first two entries and equality of
the previous two entries at every step imply equality of the next
entry by substitution. All integer constants are exact in binary64.
For `j ≤ 16` a conservative bound on the magnitude is `(10⁸)^j`
by induction. Before rounding, the two previous entries can contribute
at most `(31 × 10⁶ + 30) × (10⁸)^(j-1)` in any numerator. There is
ample headroom for rounding, the final division and a factor of 10⁶ from
weights. Input bounds exclude nonfinite operands. The argument assumes
IEEE binary64 with gradual underflow, ordinary operator rounding and no
contraction or reassociation.

[Astropy's unconstrained branch](https://github.com/astropy/astropy/blob/v7.2.4/astropy/modeling/fitting.py#L1204-L1265)
multiplies by one and copies rows to a new C-order array for absent
weights. Multiplication by one preserves the admitted values and signed
zeros. For vector weights the number of samples exceeds the column
count, so the initial broadcast always fails. Astropy then multiplies
the transposed matrix by the vector, copies those rows and returns a
transpose view. The accelerated code applies a weight to the completed
entry only. It fills a new C-order owner of the same shape and returns
its transpose for that case. No input or previous result is reused.

This establishes the recurrence and layout argument under the stated
assumptions. There is no formal verification of the compiled binary,
NumPy, SciPy or the complete model state. [Differential tests](../tests/test_polynomial_fits.py)
check bytes, strides, ownership, optimizer diagnostics, model mutation,
uncertainty estimates, warnings, failure behavior and restoration. They
cover a finite set of inputs. Timing, allocation failures, pointer
addresses, traceback locations, sticky floating-point flags, arbitrary
user hooks and changes to dependency internals are outside that claim.

[Independent finite checks](../tests/test_polynomial_identities.py)
expand each basis with integer coefficients and rational arithmetic at
the 17 multiples of ¼ from −2 through 2. They exercise every degree
and both memory layouts. For this grid ordinary, Chebyshev and Hermite
results are exact as rational numbers. The Legendre comparisons allow
relative error at most 2⁻⁵⁰, with exact agreement at zero. This bound
is specific to the finite check. Comparisons with Astropy still require
identical bytes. Boundary tests include a real solar atlas coordinate
near 3.92 × 10⁻¹² and the adjacent representable value below 10⁻¹⁶.

The public fitter tests reuse a single model and optimizer after a
successful fit, a nonfinite-input error and removal of that sample.
Removing a point can leave 255 or 256 rows, changing which implementation
builds the next matrix. The tests then exercise an iteration limit,
numerical differentiation and another analytical fit. At each step they
compare warnings, parameter state, constraint caches and fit diagnostics
to Astropy. The matrix tests also use overlapping read-only slices for
coordinates, weights and responses across a range of binary exponents.

See the [spectroscopy report](benchmarks/development268/README.md) for
the full SDSS quickstart and the fits of up to 4,057,462 solar samples.
