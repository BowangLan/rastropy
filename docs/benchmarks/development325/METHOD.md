# CCDProc reduction and Palomar cosmic-ray measurements

## What is timed

Run the same [31 guide statements](https://github.com/astropy/ccdproc/blob/f078a443076ad87ba4bf9250d525f0c9ff68c3cf/docs/reduction_toolbox.rst#L39-L339)
with the [existing observer](../../../benchmarks/ccd_reduction.py), including
both cosmic-ray methods, deterministic generators, logging and snapshots.
Only this complete guide contributes to the CCDProc project result.

For separate operation measurements, use the same three nested regions of
Palomar LFC exposure [ccd.043.0.fits](https://zenodo.org/records/3254683)
as the [prior detector study](../development313/METHOD.md). Retain the
overscan and start with the recorded counts, converted to float64.
Time these operations independently.

* Run the public CCDProc `cosmicray_lacosmic` on a prepared CCDData in ADU,
  with gain 1.1, read noise 5 and sigclip 5. Include all iterations, mask
  creation, cleaning, CCDData copying and unit handling.
* Time the detector's internal 7-pixel separable median on a prepared
  float32 electron plane. The input is the same counts multiplied by
  the gain rounded first to float32, then cast to float32 after scaling.
  This diagnostic samples one of the operations in cosmic-ray detection.
  It carries no independent project weight.

| Input | Shape | Rounds | Guide calls | Detector calls | Filter calls |
|---|---|---:|---:|---:|---:|
| Guide | Original examples | 32 | 3 | — | — |
| Medium | 512 × 544 | 16 | — | 1 | 5 |
| Large | 1,536 × 1,568 | 12 | — | 1 | 3 |
| Super | 4,128 × 2,080 | 8 | — | 1 | 1 |

## Paired controls

The [workflow](../../../.github/workflows/ccd-lacosmic.yml) uses the same
[consumer lock](../development267/consumer/uv.lock) on each host. Each
size gets one CPU and four persistent processes. Stock and repeat run
without importing Rastropy. Both scoped processes load the same release
extension. Previous settings turn off the new filters with
`accelerate_ccdproc(lacosmic=False)`. Current settings use the default
scope. Both add `accelerate_uncertainties()` for the guide. Include entry
and restoration per invocation. Exclude imports at process startup, FITS
reading, frame preparation, explicit collection and post-call hashing.
The initial visit primes each arm and traces dispatch. Discard that visit
from timing. Retain all subsequent samples.

The [balanced schedule](../development275/schedule.py) uses the same seed
and block design as the previous study. Average invocations within each
round and process before dividing times. Report medians over rounds and
central 95% intervals from 10,000 paired bootstrap resamples with seed
2842026. Withhold speedups unless the entire stock/repeat interval is in
[0.95, 1.05]. Call a gain clear if its median exceeds 1.05 and the lower
endpoint exceeds one. Require a lower endpoint of at least 100 for the
project target. Report wall and process clocks separately. Peak process
RSS includes preparation and validation.

## Acceptance

The [driver](run.py) compares all captured array bytes and metadata via
SHA-256, warnings and restoration after every invocation. Require five
accelerated filters per guide replay, 17 per Palomar detector call and
one per standalone filter when enabled. The detector checks include all
mask bits and cleaned pixel bits, input integrity and independent storage.
Compare each job with its local stock observations. The guide may differ
across CPUs in overscan reduction and later arithmetic. Require a complete
match with a previously observed stock CPU profile to update the project
chart. Any mismatch requires investigation before publication.
