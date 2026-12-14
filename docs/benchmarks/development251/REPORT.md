# Palomar FITS reads and CCD preparation

On two **8,388,608-pixel** images, changing the interpolation import
and wrapping the existing code in `accelerate_fits()` reduced the
median from about 4.2 seconds to 209–223 ms. Calling the additional
`prepare_ccd_image` helper brought it to 85–93 ms. Both comparisons
passed the prespecified direction rule on both images. **No comparison
reached 100×.** The engineering target still has zero of ten qualifying
whole projects.

[Interactive results](timings.html) · [All intervals and controls](METRICS.md) ·
[Machine-readable audit](AUDIT.json) · [Proof and gaps](PROOF.md) ·
[Reproduce with uv](REPRODUCE.md)

## From opening the files to a repaired array

Each timing below includes both FITS inputs, overscan subtraction,
flat normalization, masking, the requested window, the Gaussian kernel
and interpolation. The last two columns give ratios of medians with
95% bootstrap intervals. The helper needs an explicit change to caller
code. Only the two import/context paths retain the existing sequence
of NumPy operations.

| Band and shape | Astropy (ms) | Interpolation import (ms) | Import + FITS scope (ms) | Combined helper (ms) | Import + scope gain | Helper gain |
|---|---:|---:|---:|---:|---:|---:|
| g · 512 × 512 | 814.85 | 682.18 | 583.18 | 31.56 | 1.40× [1.22, 1.76] | 25.82× [22.18, 32.52] |
| i · 512 × 512 | 711.61 | 586.84 | 449.67 | 34.78 | 1.58× [1.28, 2.54] | 20.46× [12.11, 25.98] |
| g · 2,048 × 2,048 | 2,052.87 | 301.67 | 216.73 | 71.52 | 9.47× [8.15, 10.63] | 28.70× [27.06, 32.29] |
| i · 2,048 × 2,048 | 1,982.17 | 275.66 | 183.69 | 61.02 | 10.79× [7.32, 11.83] | 32.48× [26.93, 35.62] |
| g · 4,096 × 2,048 | 4,159.63 | 251.21 | 223.22 | 84.69 | 18.63× [15.66, 21.64] | 49.12× [37.52, 51.44] |
| i · 4,096 × 2,048 | 4,187.48 | 238.44 | 208.76 | 93.16 | 20.06× [17.64, 21.17] | 44.95× [40.41, 49.76] |

**Control failures matter.** For the 512² i exposure and both 2,048²
exposures the repeated stock medians drifted outside [0.95, 1.05].
Their speedups are descriptive and the direction is inconclusive.
The two largest images and 512² g passed the direction rule for both
new paths. Only the largest i case passed the stricter stock interval
test for the complete reduction. The large differences between the
preparation times at different sizes are another reason to use
within-case comparisons.

**How much did the new work add?** On the largest g and i windows,
relative to the existing interpolation accelerator, the combined
helper was 2.97× and 2.56× faster. The incremental gain from the
FITS scope alone was 1.14× [1.01, 1.34] for i. The g interval
[0.96, 1.42] included one. The larger ratios against stock also
include the existing sparse interpolation implementation. Even
after combining preparation and interpolation, the largest median
times would have to fall below about 42 ms to reach a 100× point
estimate before applying the confidence and control criteria.

## Original FITS calls in isolation

For one and six files, respectively, the median gains from the
scope were 1.37× [1.23, 1.51] and 1.35× [1.19, 1.40]. These passed
the direction rule. For all fourteen files the original and scoped
medians were 578 and 423 ms, but stock repeated at 532 ms and the
direction was inconclusive. All three stock intervals exceeded the
±5% stability band. The [tables](METRICS.md) retain every comparison,
including the separate read windows inside the reductions.

## What these measurements cover

The input files are genuine Palomar LFC exposures from the
[Tollerud and Craig dataset](https://doi.org/10.5281/zenodo.3254683)
([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)).
[Astropy documents the pseudo-integer convention](https://docs.astropy.org/en/stable/io/fits/usage/image.html).
The CCD reduction guide describes [row overscan and trimming](https://www.astropy.org/ccd-reduction-and-photometry-guide/v/dev/notebooks/02-02-Calibrating-bias-images.html)
and [mask creation](https://www.astropy.org/ccd-reduction-and-photometry-guide/v/dev/notebooks/08-02-Creating-a-mask.html).
The [previous study](../development250/design.md) explains the
motivation for interpolation. We chose the thresholds, overscan
section, windows, order of processing and filter. This is a measured
reduction recipe and a separate FITS batch loading workload. Neither
implements a full CCDProc project.

### Unchanged FITS reads

```python
from astropy.io.fits import getdata
import rastropy

with rastropy.accelerate_fits():
    frames = [getdata(path, header=True, memmap=False) for path in paths]
```

[The batch worker](collection.py) holds every image and header until
all reads finish, including context exit. The first batch contains one
bias, the second six biases and the third all six biases, six flats and
two object frames. These are nested file sets with 8,586,240,
51,517,440 and 120,207,360 image samples. No frame is duplicated to
manufacture scale. All 14 input images match the physical samples
obtained by interpreting big-endian signed words and adding 32768.
The serialized headers match the [stock-only run](raw/collection-reference.jsonl).
The [wheel check](raw/collection-gate.jsonl) requires one verified
native decode per input. These tests use read-only regular files with
memory mapping explicitly disabled.

### Image preparation and repair

```python
from rastropy.nddata import prepare_ccd_image
from rastropy.convolution import Gaussian2DKernel

repaired = prepare_ccd_image(
    "ccd.037.0.fits",
    "ccd.014.0.fits",
    data_columns=slice(2048),
    overscan=slice(2056, 2072),
    window=(slice(4096), slice(None)),
    limits=(0.8, 1.2),
    kernel=Gaussian2DKernel(2),
)
```

The example is the largest g-band case. For i the object and flat are
043 and 017. The [worker](experiment.py) first removes the mean of the
inner 16 overscan columns independently in each row. The flat response
comes from division by its full trimmed median. Mark science pixels
outside the inclusive response cuts as missing, then select the window
and interpolate with the default direct callback. The returned array
contains overscan-corrected values. This is a mask-based repair and
does not apply a photometric flat-field correction.

The [combined helper](../../../src/rastropy/nddata/_prepare.py) can
map the stored bytes, so it needs only the flat pixels and the science
rows that contribute to the result. It still accounts for the full
flat before selecting a cutout. [Rust](../../../rust/src/flat_mask.rs)
uses an integer histogram of the exact corrected values. It evaluates
the original float32 ratio only in the output window. The implementation
can repair this private array without a second full-sized copy. There is
no result cache. Changing the interpolation import cannot change the
NumPy operations carried out by the calling program. Using the new
helper requires adopting its explicit recipe.

[Stock-only](raw/reference.jsonl) and [installed-wheel](raw/gate.jsonl)
runs agreed with [an independent NumPy implementation](oracle.py) on
all eight inputs. The six cropped images contained 5 and 4, 2,525
and 2,807, and 10,778 and 12,771 missing samples for g and i,
respectively. Every gap was filled. On untrimmed images the original
overscan-corrected data included low-response rows. The interpolator
delegated on both, matching the Astropy warning, the exact remaining
35,622 and 34,992 NaNs and all output bytes. No speedup is claimed
for those warning cases. Always retain original mask information when
you need to distinguish estimates from observations.

### Evidence and limits

The [plan](design.md) and [71 pinned files](raw/plan.sha256) were fixed
before repeated timing. Timing includes opening the inputs and obtaining
the result. Every trial allocates its own output. Profiling and dispatch
checks run on warmups. Hash checks run outside the measured interval.
A and B repeat unmodified Astropy 7.2.4. The comparison uses ratios of
medians and resamples whole rounds together 20,000 times with seed 251.
Intervals assume exchangeable rounds. They do not correct for multiple
testing, cache state or changes in host load. Results from earlier
runs should not be divided by these times. The measured RSS is a
process high-water mark and can include earlier roles.

* The [installed CPython 3.12 wheel](rastropy-0.13.0-cp312-cp312-manylinux_2_38_x86_64.whl)
  passed [19,784 tests and 389 subtests](raw/complete.log), with 11
  warnings. The two skips were CCDProc modules covered in a separate
  [772-test run](raw/consumer.log). The [focused run](raw/focus.log)
  passed 1,710 tests, including 191 helper tests and 91 private-read
  tests. Counts overlap. [220 Rust tests](raw/rust.log) passed.
  An [independent sdist rebuild](raw/rebuild.json) reproduced all
  75 package payloads. The volume of tests does not establish general
  behavioral equivalence.
* [The proof document](PROOF.md) explains the 71 solver obligations,
  their premises and outstanding implementation gaps.
  [The all-code ramps](raw/detector.json) compared 1,835,008 actual
  sample outputs with an independent signed-integer sort and rational
  expression. This covers every unsigned detector code in each of
  28 scenarios.
* [The public source sample](../development229/SURVEY.md) provides
  an engineering denominator for selected calls. [214 comparisons](raw/recurrence.json)
  exercise 107 names in automatic and forced-reference modes. These
  names occur at 2,581 of 2,848 static sites in ten packages.
  Ninety names share reference objects. Seventeen resolve differently.
  Static spellings cannot estimate execution time or usage frequency.
  The [103-entry inventory](../../api-inventory.md) remains at 40
  guarded native, 29 partial and 34 reference entries.
* The [ten-project goal](../../workflow-mix.md) still requires nine
  qualified complete project workflows. These operations add no
  project votes. They provide no estimate of the percentage of
  astronomers whose workflows reach 100×.

All [300 timed reductions](raw/measure.jsonl), [108 timed batches](raw/collection-measure.jsonl)
and 39 warmups passed verification. [512 audit tests](raw/audit.log)
passed against the retained journals. This development build uses
CPython 3.12 on Linux x86-64. Identify it by the digest in the audit.
