# CCDProc detector noise, spatial medians and cosmic-ray cleaning

The [CCDProc reduction guide](https://ccdproc.readthedocs.io/en/latest/reduction_toolbox.html)
uses two methods to reject cosmic rays. Rastropy accelerates the spatial
median in `cosmicray_median` and the separable medians inside Astro-SCRAPPY
in `cosmicray_lacosmic`. The [guide replay](benchmarks/development325/README.md)
includes both.

## L.A.Cosmic

```python
import ccdproc
import rastropy

# ccd is an Astropy CCDData image in ADU.
with rastropy.accelerate_ccdproc() as run:
    result = ccdproc.cosmicray_lacosmic(ccd, sigclip=5, gain=1.1, readnoise=5.0)
print(run.separable_medians)
```

The scope temporarily replaces three internal filter bindings in the
pinned Astro-SCRAPPY 1.3.0 detector. Earlier imports of the public
detector and CCDProc function still work. The public filter utilities
keep their original bindings. Set `lacosmic=False` to skip these hooks.
The scope uses the same ownership and restoration rules as the other
CCDProc methods. A foreign replacement is retained and reported on exit.

The verified [consumer lock](benchmarks/development267/consumer/uv.lock)
uses CPython 3.12 on x86-64 Linux, CCDProc 2.5.1, Astropy 7.2.4, NumPy
2.5.5 and SciPy 1.18.1. The adapter checks both Astro-SCRAPPY extension
hashes. It accepts native aligned contiguous float32 planes of 256
through 16,777,216 pixels, at most 65,536 columns, with both dimensions
at least the filter width. An exceptional pixel, subnormal or negative
zero sends the whole filter invocation to the original utility. This
rule applies to intermediate planes. Input CCDData can have a different
dtype. See [assumptions and validation](benchmarks/development325/PROOF.md).

## Tiled detector

To run the entire detector in Rust for larger images, set
`fused_lacosmic=True`. The existing scope without this option is still
the default. In the [paired guide comparison](benchmarks/development331/REPORT.md)
the default finished sooner on the 100 × 232 example. The larger
Palomar images used four detector passes and benefited from fusion.

```python
import ccdproc
import rastropy

with rastropy.accelerate_ccdproc(fused_lacosmic=True) as run:
    result = ccdproc.cosmicray_lacosmic(ccd, sigclip=5, gain=1.1, readnoise=5.0)
print(run.detectors, run.detector_iterations, run.separable_medians)
```

Every successful fused call increments `detectors` once and adds its
actual iteration count to `detector_iterations`. The separate filter
counter only counts individual calls outside fusion. CCDProc retains
its normal input checks, units, gain handling, uncertainty, metadata
and mask merge behavior.

The option requires `lacosmic=True` and checks a third extension hash
for Astro-SCRAPPY's image utilities in the same locked environment.
During the scope, the public `astroscrappy.detect_cosmics` binding is
also wrapped. Previously imported CCDProc functions still find it.
Previously imported detector aliases and direct imports from the
compiled submodule keep the original loop and can use individual
Rust filters. A disabled backend runs the original paths.

* Use a plain aligned C-contiguous native float32 or float64 image,
  with at least nine rows and columns, 256 to 16,777,216 pixels,
  and at most 65,536 columns. A mask can be absent or a matching
  contiguous bool or uint8 array with bytes 0 and 1.
* The detector accepts separable medians, `fsmode="median"`,
  `cleantype="meanmask"`, 1 to 16 iterations, no background or
  variance plane, no explicit PSF, and no verbose logging. The
  [adapter](../src/rastropy/_lacosmic.py) also validates unused PSF
  arguments, parameter types, NumPy error settings and bindings.
* At the detector boundary the gain range is 1/256 to 1,024. Read
  noise is at most 65,536. Detection parameters must be finite and
  nonnegative, at most 10¹⁰, and at least 2⁻¹⁶ when nonzero. Raw
  magnitudes must be zero or between 2⁻²⁴ and 2²⁵. Scaled and repaired
  intensities and variances must be zero or have magnitude between
  2⁻²⁴ and 2³⁸. Negative zero is excluded. At least one pixel must
  survive the bad-pixel and saturation masks. Unsupported inputs
  delegate to the original detector, which can still use the separate
  median hooks. Avoid fully masked images because the reference sky
  selection requires a nonempty population.

The fused detector checks the full image once. After a pass with hits,
Rust encloses the affected areas in rectangles. It includes each hit,
the two-pixel repair radius and the eight-pixel range of the next
detection. All rectangles read the same input image before any repair.
A repeated hit still counts, even if it was already in the mask.

See the [scheduling argument](benchmarks/development331/PROOF.md),
[original detector derivation](benchmarks/development326/PROOF.md)
and [recorded workloads](benchmarks/development331/README.md).

## Estimating detector noise

Use [create_deviation](https://docs.astropy.org/projects/ccdproc/en/latest/api/ccdproc.create_deviation.html)
for a noise estimate from a detector gain and read noise. Call through
the module inside the scope. Keep the scope open across a sequence of
frames. Opening both CCDProc and uncertainty scopes for one noise
estimate slowed the medium [Palomar case](benchmarks/development306/REPORT.md).

```python
import ccdproc
import numpy as np
from astropy import units as u
from astropy.nddata import CCDData
import rastropy

raw = CCDData(np.full((512, 544), 900.0), unit=u.adu)
gain = 1.1 * u.electron / u.adu
with rastropy.accelerate_ccdproc() as run:
    result = ccdproc.create_deviation(raw, gain=gain, readnoise=5 * u.electron)
print(result.uncertainty.array[0, 0], result.unit, run.deviations)
```

CCDProc retains the original ADU pixels and attaches a standard deviation
to a copy. The log about replacing negative values appears even for
positive images unless `disregard_nan=True`. That option changes the
calculation for negative signals. The `deviations` counter tracks noise
planes computed in Rust.

The native path handles ordinary CCDData with a native, aligned,
C-contiguous float64 image of 4,096 through 16,777,216 pixels. Use a
positive scalar gain and a scalar read noise with consistent units.
The [exact bounds](benchmarks/development306/PROOF.md) exclude
nonfinite and extreme inputs. For median cleaning the new Rust step
requires matching float64 error planes with no zero divisors. Other
error inputs can still use the accelerated median and original residual
calculation. CCDProc retains its unit checks, copy and metadata handling.

## Propagating independent errors

The `uncertainties` scope works with ordinary Astropy `CCDData` and
`NDDataRef` objects. It does not require CCDProc. For a complete example
with simulated bias, gain, flat field and masks, run the
[same Astropy program](../examples/ccd_errors.py) twice from a synced checkout.

```sh
out=$(mktemp -d)
uv run --locked python examples/ccd_errors.py "$out/stock.fits"
uv run --locked python -m rastropy --scope uncertainties --audit examples/ccd_errors.py "$out/fast.fits"
cmp "$out/stock.fits" "$out/fast.fits"
```

For gain correction alone, start with `accelerate_uncertainties()`.
For reductions that also call `ccdproc.cosmicray_median`, open both scopes
around the loop to amortize setup. Use a synchronous main-thread block.

```python
import rastropy

with rastropy.accelerate_ccdproc(), rastropy.accelerate_uncertainties() as errors:
    for image in exposures:
        corrected = image.subtract(master_bias).multiply(gain).divide(flat)
        clean = ccdproc.cosmicray_median(corrected, mbox=11, rbox=11, gbox=5)
        save(clean)
print(errors.accepted, errors.declined, errors.restored)
```

The counters describe calls reaching the four propagation methods. A
disabled or unavailable hook records no such calls. The Rust path handles
independent `StdDevUncertainty` planes in add, subtract, multiply and divide.
It requires Astropy 7.2.4 with NumPy 2.4.6 or 2.5.5, Linux x86-64, and
one to three dimensional contiguous float64 planes with 4,096 to 16,777,216
elements. If only the left operand has errors, its error plane may
contain the positive quiet NaN that CCDProc uses for missing errors.
See [the marker and arithmetic checks](benchmarks/development313/PROOF.md)
and [Palomar timings](benchmarks/development313/REPORT.md).
Astropy handles correlations, unit conversions, unsupported layouts
and other nonfinite errors. See [the original restrictions](benchmarks/development284/PROOF.md)
and [whole reductions and gain timing](benchmarks/development284/REPORT.md).

## CCDData arithmetic

Use `with rastropy.accelerate_uncertainties(ccd_arithmetic=True) as run:`
or `python -m rastropy --scope ccd-arithmetic --audit script.py` for
default CCDData arithmetic on plain float64 images. Inspect
`run.arithmetic` for Rust pixel operations, `run.propagated` for those
with errors and `run.copies` for Python/NumPy copies. The original
`accepted` and `declined` counters cover standalone propagation only.

The [four-way comparison](benchmarks/development328/README.md) shows
where the option helps and where it costs time. The [contract](benchmarks/development328/PROOF.md)
describes the supported inputs, reference behavior and unresolved gaps.

## Apply the scope to existing code

Use Python 3.12 on Linux x86-64 for the tested profile. From the repository
root with a Rust toolchain and uv installed, run the following in a fresh
checkout. The example uses the optional [consumer lock](benchmarks/development267/consumer/uv.lock).

```sh
uv sync --locked --python 3.12
profile=docs/benchmarks/development267/consumer
uv sync --locked --project "$profile" --python 3.12
PYTHONPATH="$PWD/src" uv run --no-sync --locked --project "$profile" python
```

```python
import ccdproc
import numpy as np
from astropy.nddata import CCDData, StdDevUncertainty
import rastropy

pixels = np.random.default_rng(17).normal(1000, 5, (256, 256))
pixels[120, 55] = 32000
image = CCDData(
    pixels, unit="adu",
    uncertainty=StdDevUncertainty(np.full_like(pixels, 5.0)),
)
with rastropy.accelerate_ccdproc() as run:
    clean = ccdproc.cosmicray_median(image, mbox=11, gbox=5, rbox=11)
    background = ccdproc.median_filter(clean, size=11)
assert clean.mask[120, 55]
print(run.spatial_medians, run.restored)
```

The scope accelerates the CCDProc calls above in addition to
[stack combination](exposure-reductions.md). Use the module names after
entering the scope. Functions copied before entry keep their original
bindings. An earlier alias of `cosmicray_median` called on CCDData may
still reach the accelerated recursive ndarray operation. Direct SciPy
calls are unchanged. The counter reports how many spatial medians ran
in Rust. A matching detection and replacement pair uses one median.

The result is an ordinary CCDData object for a CCDData input. The cosmic-ray
method retains the original CCDProc copy, uncertainty and mask-combination
steps. On raw arrays it returns the cleaned array and the detection mask.
CCDProc's standalone `median_filter` copies metadata and unit but does
not propagate the mask or uncertainty. Inspect masks and variance models
for the observation in hand. A flagged pixel may be a bright source.

## Images with repeated pixel values

Use the same scope for quantized images. The following example estimates
a local background in ADU. Check for existing masks and flagged detector
regions before using the result. The median filter ignores the mask.

```python
import ccdproc
from astropy.nddata import CCDData
import rastropy

raw = CCDData.read("ccd.043.0.fits", unit="adu")
with rastropy.accelerate_ccdproc() as run:
    background = ccdproc.median_filter(raw.data, size=11)
print(run.spatial_medians, run.palette_medians, run.resolved_windows)
```

The counters describe all native median calls, the subset using
histograms, and the individual windows where a compressed code could
represent multiple intensities. For those windows Rust selects the
middle value from the original pixels. Every call builds new working
storage. Editing the data between calls is supported.

This path needs AVX2 on x86-64, at least 131,072 pixels, 32 rows and
48 columns. The usual upper limit still applies. Continuous data and
images with too many distinct levels can use the earlier rank filter.
Histogram storage includes two additional bytes per input position
plus bucket and column counts. The existing float64 promotion and
output arrays occupy separate memory.

See the [measurements on Palomar images](benchmarks/development287/REPORT.md)
and [assumptions behind the rank calculation](benchmarks/development287/PROOF.md).

## Input contract

* The measured combination is CCDProc 2.5.1, Astropy 7.2.4, NumPy 2.5.5
  and SciPy 1.18.1. The scope checks the installed CCDProc core source
  digest and original descriptors. Replaced functions, other versions
  and a disabled backend can lead to ordinary execution.
* The filter accepts a 2D, aligned, C-contiguous, native-endian ndarray
  of 256 through 16,777,216 elements. Supported dtypes are float32,
  float64 and signed or unsigned 8-, 16- and 32-bit integers. The
  kernel accepts finite normal values and positive zero. It declines
  negative zero, subnormals and nonfinite values. Conversion to float64
  is exact for these types. Output pixels retain their original dtype.
* `median_filter` supports one odd square size from 3 through 15,
  including a pair of identical built-in integers. It uses SciPy's
  default reflected padding and origin. Explicit output arrays,
  footprints, other modes and custom axes keep SciPy's own behavior.
  A plain CCDData wrapper with ordinary dict or OrderedDict metadata
  can take this route.
* `cosmicray_median` accepts a supported `mbox`, `rbox=0` or `rbox=mbox`,
  and integral `gbox` between 0 and 127. The threshold is a built-in
  float or integer within ±10²⁰. At the array boundary the error
  can be `None`, a built-in float or a matching numeric ndarray.
  For CCDData, CCDProc checks the error image dimensions first. Missing
  uncertainty or an invalid error input can raise the original exception.
* Enter the scope once on the main thread, with ordinary NumPy error
  settings and no concurrent mutations. It temporarily wraps bindings
  in CCDProc and Astropy. The accelerated path checks the current context.
  The original functions are restored on normal or exceptional exit.
  Replacing an owned binding during use raises a restoration error and
  leaves the external replacement intact. As with any module patch,
  other threads may see the wrappers. Use `rastropy.use_backend("astropy")`
  to force ordinary calls within the scope.

See [the rank argument and open obligations](benchmarks/development267/PROOF.md),
[direct tests](../tests/test_spatial_median.py) and
[CCDProc tests](../tests/test_ccdproc_median.py). An image entering the
Rust path does not guarantee a speedup for the entire workflow.
