# Gaussian spectral lines and images

## Spectral lines

Use `rastropy.accelerate_gaussians()` around an Astropy `Gaussian1D`
call or a fit that uses the model's analytic derivatives. For an existing
script use `uv run python -m rastropy --scope gaussians --audit lines.py`.
The same model can be constructed before entering the scope.

```python
import numpy as np
from astropy.modeling import fitting, models
import rastropy

x = np.linspace(-12, 12, 8192)
flux = models.Gaussian1D(0.83, 0.2, 0.7)(x)
initial = models.Gaussian1D(0.8, 0, 1)
fitter = fitting.TRFLSQFitter()
with rastropy.accelerate_gaussians() as scope:
    fitted = fitter(initial, x, flux)
    residual = flux - fitted(x)
print(fitted.parameters, scope.lines, scope.derivatives, scope.restored)
```

`lines` and `derivatives` count successful native calls to `evaluate`
and `fit_deriv`. The existing image counters in `snapshot()` are unchanged.
`fallbacks` includes both line and image calls. An ordinary model call
or fitter looks up these static methods during the scope. A previously
saved reference to a static method continues to call the original.

Use Astropy 7.2.4 and NumPy 2.4.6 or 2.5.5 on Linux x86-64 with ordinary
rounding and error settings. At the static method boundary supply a
one-dimensional, aligned, C-contiguous native float64 array or NumPy
memory map with 4,096 to 16,777,216 samples. Supply four positional
arguments and no keywords. Coordinates, amplitudes and centers must
be finite with magnitude at most 10¹². Width must be in [10⁻⁹, 10⁹].
Supported parameters include Python floats and integers, NumPy float64
scalars and one-element float64 vectors. Integer widths stop at 100,000.
The model's own argument handling still runs before this check.

For narrow lines Rust can skip the exponential on distant tails that
round to zero. The [observed spectra](benchmarks/development312/README.md)
show how this compares with the cost of fitting all windows, including
cases that did not converge. See [the numerical assumptions and tests](benchmarks/development312/PROOF.md)
before enabling the scope for a new dataset.

## Gaussian images

Use this optional scope when rendering a catalog of many small, overlapping
Gaussian sources or evaluating one model on a dense grid. The catalog path
can remove a Python loop over sources. The grid path keeps Astropy's input
and output processing. Fitting, integration, photometry, plotting and file
I/O are separate costs.

For `discretize_method="integrate"`, use the separate
[Gaussian integration scope](convolution.md#integrated-gaussians).
The [M67 example](benchmarks/development301/README.md) compares
rendering and aperture measurements on the same observed plate.

## Evaluate a model

```python
import numpy as np
from astropy.modeling.models import Gaussian2D
import rastropy as r

y, x = np.indices((256, 512), dtype=np.float64)
star = Gaussian2D(100.0, 250.5, 124.5, 3.2, 2.4, 0.2)
reference = star(x, y)
with r.accelerate_gaussians() as scope:
    image = star(x, y)
assert image.tobytes() == reference.tobytes()
print(scope.snapshot())
```

The guard accepts Astropy 7.2.4 with NumPy 2.4.6 or 2.5.5. At the
[Gaussian2D.evaluate](https://docs.astropy.org/en/stable/api/astropy.modeling.functional_models.Gaussian2D.html)
boundary the two inputs must be ordinary, aligned, C-contiguous native
float64 arrays of the same 2D shape, with 256 through 16,777,216 elements.
Parameters must be supported scalar numbers or one-element float64 vectors.
Coordinates and parameter magnitudes are bounded by 10⁸, each standard
deviation is at least 0.0001 and |θ| ≤ 100 radians. The direct evaluation
path requires eight positional arguments. The usual model call prepares them.

## Render a catalog

Use Python 3.12, Photutils 3.1.1, Astropy 7.2.4 and NumPy 2.5.5 for this
path. Photutils is optional. The example uses the
[Photutils dataset API](https://photutils.readthedocs.io/en/stable/api/photutils.datasets.make_model_image.html).

```python
from astropy.modeling.models import Gaussian2D
from astropy.table import QTable
from photutils import datasets
import rastropy as r

stars = QTable({
    "x_mean": [3.5, 7.1, 7.7],
    "y_mean": [0.3, 5.8, 6.2],
    "amplitude": [10.0, 51.0, 4.0],
    "local_bkg": [0.0, 0.1, 0.0],
})
model = Gaussian2D(x_stddev=1.2, y_stddev=1.1)

def render():
    return datasets.make_model_image(
        (16, 24), model, stars, x_name="x_mean", y_name="y_mean"
    )

expected = render()
with r.accelerate_gaussians(photutils=True) as scope:
    image = render()
assert image.tobytes() == expected.tobytes()
print(scope.snapshot())
```

Call through `datasets` inside the scope. A local function alias captured
before entry bypasses batching. The example uses unitless peak amplitudes.
A `flux` column alone does not set the Gaussian amplitude.

* The template must be a plain single Gaussian2D with ordinary, untied,
  unitless scalar parameters and the default bounding box. Both the template
  and the effective per-row parameters must pass the checks. Photutils
  inspects the template before applying column overrides.
* Use an exact `Table` or `QTable` with 1 to 1,000,000 rows, unmasked
  unindexed plain `Column` objects, aligned contiguous 1D native float64
  or int64 values, and no units. Supply `x_mean` and `y_mean` as named
  above. Other accepted names are `amplitude`, `x_stddev`, `y_stddev`,
  `theta`, `id`, `flux` and `local_bkg`.
* Both centers must be within ±10⁶ pixels, standard deviations within
  [0.01, 1024] pixels, |θ| ≤ 100 radians and amplitude and background
  magnitudes at most 10²⁰. Use `discretize_method="center"`, no parameter
  remapping, and no progress bar. `bbox_factor` defaults to 5.5 and
  may be in [0.125, 16].
* The image and optional fixed `model_shape` use positive built-in
  integers or pairs up to 65,536 per dimension. The image limit is
  67,108,864 pixels. Overlap with the image may total at most 16,777,216
  pixels across sources, counting each overlapping source separately.
  Inputs near these ceilings can require over a GiB of free memory.

## Scope and fallback

On entry Rastropy temporarily replaces the static evaluation descriptor.
With `photutils=True` it additionally replaces the matching functions in
`photutils.datasets`, `datasets.images` and `datasets.examples`. The latter
requires the expected Photutils version and original bindings. Enable the
scope only on the main thread, without nesting, concurrent mutation or
third-party patches. Changes to those bindings are visible process-wide.
Acceleration checks the current context and NumPy's default error settings.
Calls outside the numeric guards use the original implementation. In
particular, a delegated Photutils call suppresses the inner grid path.
Use `r.use_backend("astropy")` to request delegation.

`scope.snapshot()` reports grids, images, fallbacks, active state and
restoration. Each accepted catalog counts once. One delegated catalog
can cause several delegated model evaluations. Normal and exceptional
exit restore owned bindings. An unexpected replacement is left in place
and reported, with a runtime error on otherwise normal exit. The scope
is single-use. Avoid passing live wrappers between threads or tasks.

## Why these transformations should agree

* Given identical finite coefficients and the same binary64 operations,
  the Rust polynomial evaluates the reference tree. In particular the
  mixed term is `(b * dx) * dy`. The kernel uses no fast math. NumPy
  calculates the coefficients and exponential. See [Astropy's expression](https://github.com/astropy/astropy/blob/v7.2.4/astropy/modeling/functional_models.py#L478).
* For a computed half extent `d` and center `c`, use
  `ceil((c + d) - (c - d))`. The translated endpoints matter at rounding
  boundaries. For integer width `w` the interval starts at `ceil(c - w/2)`
  and ends before `start + w`. Intersecting each axis with the image
  drops empty rectangles. This follows the center rule in the
  [Photutils renderer](https://github.com/astropy/photutils/blob/3.1.1/photutils/datasets/images.py).
* Given those rectangles, the Rust bounds checks establish that every
  output index is inside the image. The sum of their areas is the exact
  weight count. Sequential row traversal consumes that count once. By
  induction on table rows, each pixel starts at zero and receives the
  same ordered additions of `amplitude * weight + background`. This
  argument assumes the same weights, backgrounds and per-operation
  rounding. No sorting or parallel reduction changes the addition order.

These are conditional arguments about indexing and arithmetic. There is
no formal proof of end-to-end equivalence. Exact agreement of batched and
per-row transcendental functions and bounding-box decisions on other CPUs
or math libraries is an empirical question. Undocumented model hooks,
external side effects of model copying, warning source locations, object
introspection, floating-point status flags and concurrent state are
outside the comparison. The tests compare specific warnings and exceptions,
input state, output bytes and storage, repeat calls, fallback and binding
restoration. See [grid tests](../tests/test_gaussian.py),
[catalog tests](../tests/test_photutils_models.py) and the
[controlled guide and SDSS measurements](benchmarks/development266/README.md).
