# Repairing missing pixels in Palomar observations

**The largest images took 0.33–0.34 s from FITS input to repaired
array, down from 4.29–4.35 s.** This includes opening both files,
preparing the mask and running `interpolate_replace_nans`. The observed
gains for the full recipe were 12.71× and 13.03×. All six file-to-image
comparisons met the planned rule for a faster result. None qualified at
100×. The ten-project target remains **0 of 10 qualified**, with nine
required.

[Explore the timings](timings.html) · [All results and controls](METRICS.md) ·
[Reproduce with uv](REPRODUCE.md) · [Proof obligations](PROOF.md) ·
[Machine-readable audit](AUDIT.json)

## What changed in elapsed time

Each entry is the stock median divided by the installed wheel median.
Brackets show the 95% paired bootstrap interval for the file-to-image
measurement. The last column gives descriptive ratios for just the
public interpolation call, including allocations.

| Image size | Band | File to image | Interpolation only |
|---|---|---:|---:|
| 512 × 512 | g | 1.29× [1.14, 1.55] | 136.92× |
| 512 × 512 | i | 1.35× [1.25, 1.53] | 162.62× |
| 2,048 × 2,048 | g | 6.94× [6.06, 7.44] | 144.39× |
| 2,048 × 2,048 | i | 6.93× [6.63, 7.67] | 132.06× |
| 4,096 × 2,048 | g | 13.03× [11.63, 14.91] | 163.35× |
| 4,096 × 2,048 | i | 12.71× [11.24, 14.32] | 138.16× |

**Why no 100× result qualifies.** All six interpolation lower bounds
exceeded 100. For every case the confidence interval for two repetitions
of stock Astropy extended outside the preset ±5% range. Under the
separate direction rule, g-band interpolation at the two smaller sizes
was inconclusive. The other four helper comparisons were faster.

The original largest images took about 320 ms just to prepare. Holding
those preparation times fixed, even free interpolation could yield at
most 13.57× in g and 13.41× in i on the recorded stock calls. Reaching
100× requires reducing the time to read and prepare those images by at
least 7.37× and 7.46× respectively, even under that optimistic assumption.
The [calculation](METRICS.md#what-if-interpolation-took-no-time) is a
conditional analysis added after the plan was frozen. The measured
preparation times themselves varied. In particular, the unchanged
preparation stage for the large i image met the direction rule. This
illustrates the risk of interpreting small differences on this host.

**Downstream check.** The SImMER quick-look function used two 800 × 800
images per band. The i comparison measured 1.47× [1.38, 1.74] and passed
the direction rule. In g the measured ratio was 1.55× [1.43, 1.65], but
the repeated stock median ratio was 0.904. The g result is inconclusive.
Neither reached 100×. Registration, combining the images and saving them
remain in the timed call.

## Why this operation

[Astropy's interpolation helper](https://docs.astropy.org/en/stable/api/astropy.convolution.interpolate_replace_nans.html)
fills missing samples with a kernel-weighted average. Examples include
[LIGHTS survey processing](https://pure.rug.nl/ws/portalfiles/portal/1065684953/Zaritsky_2024_AJ_168_69.pdf#page=8),
[DKIST bad-pixel calibration](https://docs.dkist.nso.edu/projects/dl-nirsp/en/latest/bad_pixel_calibration.html)
and [SImMER image registration](https://simmer.readthedocs.io/en/stable/_modules/simmer/image/).
We selected this operation because a detector image may contain many
millions of good pixels and only a few thousand bad ones.

```python
from rastropy.convolution import Gaussian2DKernel, interpolate_replace_nans

repaired = interpolate_replace_nans(image, Gaussian2DKernel(2))
```

The only change at the call site is the import. Astropy remains a
dependency. The stock helper computes a convolution across the field
when the input contains NaNs and copies back only the missing values.
[Rust](../../../rust/src/interpolate.rs) scans the image for missing
values, evaluates only those neighborhoods and patches a fresh copy.
Each estimate uses the original neighbors. The mask can exclude a
finite neighbor without changing the value finally returned at that
position. No import hook redirects third-party code.

## Data and scope

The [public Palomar LFC dataset](https://doi.org/10.5281/zenodo.3254683)
by Tollerud and Craig is available under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
We chose the thresholds, cutouts and calibration steps. This experiment
does not replicate the published LIGHTS reduction. The two filters
observe the same field, VV124. The three windows within each filter
overlap. Each trial reads its entire object file and its entire flat,
even for the smallest window. Imports, plotting and post-call validation
are outside the measured windows.

* [Preparation](experiment.py) subtracts an overscan mean from each
  row, normalizes the flat by its median, marks response outside
  [0.8, 1.2] as missing in the object and selects the window. It then
  builds a 17 × 17 Gaussian kernel with standard deviation 2 pixels.
  This recipe measures masking and repair. It does not apply a full
  photometric reduction.
* The Rust branch ran on all six cropped images in the dispatch check.
  Each output matched the reference down to the last byte. An
  [independent NumPy implementation](oracle.py) reconstructs the images
  from signed FITS data, calculates the weights and processes one
  kernel tap at a time. It agrees on input, kernel, repaired values and
  complete output digests for all eight images.
* The untrimmed 4,128 × 2,048 fields have 76,309 and 78,300 missing
  samples. Gaps wider than the available support left 35,622 and 34,992
  unresolved. Both calls delegated to Astropy and preserved the original
  warning and output. The [comparison plan](design.md) excluded those
  warning cases from the timed comparison. A user processing the complete
  fields should expect reference execution plus dispatch overhead.
* [Six real bias frames](cube.py) contributed 50,331,648 float32 samples.
  A constructed mask flagged 1,603 high outliers for a 3 × 3 × 3
  binomial filter. All replacement and full-volume bytes agreed.
  Peak resident memory in one separate worker per implementation was
  1,933.3 MiB for Astropy and 491.0 MiB for Rastropy, including data
  preparation and checks. There is no repeated speed or memory estimate
  for this case.

### Selected SImMER functions

The [comparison](registration.py) takes four unmodified functions
from the [SImMER 1.1.1 wheel](https://pypi.org/project/simmer/1.1.1/).
It binds the interpolation name explicitly and supplies only the globals
required by the quick-look branch. The study uses current locked packages,
with SciPy 1.18.1 and scikit-image 0.26.0. It omits the historical pandas
environment and replaces plot rendering with a recorder. Each pair of
offset 800 × 800 cutouts simulates a dither from one real exposure.
This tests selected code in context. It cannot establish full package
compatibility.

The [stock](raw/registration-stock.json) and [wheel](raw/registration-wheel.json)
workers matched the two repaired arrays, input checksums, shifts,
plot data and settings, 600 × 600 combined image and complete FITS file.
Offsets were (18, 61) and (23, 64) in g, (65, 80) and (70, 83) in i.
The shift file contained only the header in both cases. The [timed
function](registration_timing.py) includes reading the images, two
float64 repairs, peak finding, registration, combination, gathering
plot inputs and writing FITS and text. It excludes cutout generation
and rendering.

## How to interpret the measurements

The [sealed plan](raw/plan.sha256) fixes 74 files, including the
[design](design.md), package and test archives, scripts, independent
results and [verifier before hash insertion](raw/before-measure.py.txt).
Exploratory probes preceded the plan. All 216 primary and 72 secondary
timed calls are retained, with 18 and six warmups respectively. There
were no automatic retries. We check dispatch during warmups and science
outputs after every invocation. Timed calls run without profiling.
The host used CPU 2, one thread per library and local, warm files.

For each case A and B are the original Astropy 7.2.4 helper and C uses
the installed wheel. Twelve rounds cover all six orderings twice. A/C
divides medians. Intervals resample complete rounds jointly 20,000 times.
A 100× claim requires the 95% lower bound to reach 100 and the entire
A/B control interval to fit in [0.95, 1.05]. The weaker direction rule
also checks the size of the effect against the A/B median drift. A
failed control remains in [the tables](METRICS.md). The intervals assume
exchangeable rounds on this host. They do not correct for multiple
comparisons, changes in machine load, instrument selection or the
distribution of real workloads.

## Validation and remaining limits

* [The installed wheel](rastropy-0.13.0-cp312-cp312-manylinux_2_38_x86_64.whl)
  passed [19,498 tests and 389 subtests](raw/complete.log) with 11
  warnings. Two missing CCDProc modules were skipped in that environment
  and covered in [772 passing checks](raw/consumer.log) in a separate
  environment. The [focused suite](raw/focus.log) passed 1,125 tests,
  including 493 for interpolation. These counts overlap. [216 Rust
  tests](raw/rust2.log) and [420 audit checks](raw/audit.log) passed.
  [Rebuilding the sdist](raw/rebuild.json) matched all 74 package files.
* [93 solver obligations](raw/proof.json) establish properties of the
  modeled expressions. They leave floating-point compilation, caller
  behavior and general equivalence open. [The contract](PROOF.md)
  distinguishes the mathematical arguments from build-specific tests.
* Supplemental checks outside the timed plan enumerated
  [110,592 three-sample spectra and option combinations](raw/finite.json).
  Rust accepted all 25,248 clean cases containing gaps. Delegation
  preserved 36,320 warnings and 2,368 exception outcomes. All 46,656
  complete inputs returned unchanged independent copies.
* [The SDSS example](https://docs.astropy.org/projects/specutils/en/stable/)
  supplied a real big-endian spectrum with 3,827 samples. Applying
  [each nonempty mask bit](https://www.sdss4.org/dr17/algorithms/bitmasks/)
  separately produced 13 constructed gap patterns. Six used Rust and
  seven delegated. [All outputs and warnings](raw/spectrum.json)
  matched. The original inverse variances are positive. These stress
  tests do not classify flagged samples as scientifically unusable.
* [The inventory](../../api-inventory.md) has 40 guarded native entries,
  29 partial entries and 34 reference entries. In a separate [source
  sample](../development229/SURVEY.md), [214 comparisons](raw/recurrence.json)
  exercised 107 names in automatic and forced-reference modes. Those
  names appear at 2,581 of 2,848 direct call sites. Ninety share the
  original callable and 17 resolve differently. This counts spellings
  in selected source releases. It cannot establish runtime frequency,
  native execution, full behavioral parity or a percentage of astronomers.

The wheel is a development build of 0.13.0 for CPython 3.12 on Linux
x86-64. Identify it by [digest](AUDIT.json). Other builds can delegate
additional cases. No whole-project or population claim follows.
