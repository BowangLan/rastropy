# Spatial smoothing of the HI4PI radio cube

Measure a [spectral-cube spatial smoothing workflow](https://spectral-cube.readthedocs.io/en/latest/smoothing.html)
with Astropy's public [FFT convolution](https://docs.astropy.org/en/stable/api/astropy.convolution.convolve_fft.html).
The [script](../../../examples/hi4pi_smooth.py) reads the reduced
[HI4PI survey](https://doi.org/10.1051/0004-6361/201629178) cube from
[Learn Astropy](https://learn.astropy.org/tutorials/FITS-cubes.html).
The [download](measure.sh) and [checksum](run.py) pin the observation.
This additional radio analysis is separate from the selected moment
and image comparison tutorial. It earns no project vote.

Select a centered contiguous channel range using floor division.
Smooth each spatial plane with a Gaussian of standard deviation two
pixels. Keep spectral-cube's own treatment of fully masked channels.
Use one worker, no temporary memory map for the output and no joblib.
Write a new FITS file from the resulting HDU.

| Size | Channels | Voxels |
|---|---:|---:|
| Medium | 32 | 720,000 |
| Large | 225 | 5,062,500 |
| Super | 450 | 10,125,000 |

Each size uses a separate hosted Linux CPU. These cuts overlap.
For each size pin four separate processes to one logical CPU with
single-threaded math libraries. Two run unmodified Astropy. A third
uses a NumPy callback written specifically for these 150 by 150 planes.
It reuses the kernel spectrum and interpolation weights, checks mask
and kernel bytes, and omits the public entry checks. The fourth uses
the public Rastropy scope and the same release wheel throughout.
Only the fourth process can import Rastropy.

Run one complete warmup per process with dispatch recording for
Rastropy. Then use 12 rounds in three [balanced blocks](../development275/schedule.py)
with seed 2752026. Each process makes one complete visit per round.
Start each visit from a new scope or callback with no retained arrays.
Time scope or callback creation, FITS input, selection, kernel creation,
smoothing, FITS output and scope exit. Record elapsed and process CPU
nanoseconds and cumulative peak process RSS. Exclude imports, input
verification, collection before a visit, observation and file cleanup.
Disk cache is warm. No forced durable writes or cold-start claims.

Compare the entire FITS file by SHA-256, data and mask bytes, channel
coordinates, units, shape, dtype, strides and warnings against the stock
warmup after every call. Check bindings, input hash, build, dependencies,
traced preparation and reuse counts. Any discrepancy stops the campaign.
Retain failures. Do not repeat rounds based on timing.

Use medians of per-round wall ratios and percentile 95% intervals from
10,000 matched bootstrap samples with NumPy seed 3152026. Require the
stock / stock repeat interval to lie inside [0.95, 1.05] to report
any speed decision. A median over 1.05 and lower bound over one
indicate a gain. A median below 0.95 and upper bound below one indicate
a regression. Otherwise report an inconclusive difference. Apply this
rule separately against stock and specialized NumPy.
