# Photutils guide and full-resolution Palomar display

## Operations

* Replay all [35 blocks of the pinned aperture guide](../development266/README.md)
  and its [unchanged observer](../../../benchmarks/photutils_aperture.py).
  Time the whole controlled function, including both synthetic images,
  aperture photometry, background subtraction and four file renders.
  Include gathering the observed arrays and state. Exclude hashing.
  Only the complete guide can change the Photutils project result.
* Read and scale [one, eight or 24 distinct Palomar CCD images](../development296/frames.json).
  Follow [the display example](../../../examples/ccd_rgba.py) through
  materialization of full-size RGBA planes in FITS row order. Use 99%
  limits independently per exposure, a clipped square root stretch and
  the viridis palette. Include in-memory retention of all 8,586,240,
  68,689,920 or 206,069,760 pixels for a viewer, with an additional four
  bytes per output pixel. Exclude encoding and saving the optional PNGs.
  Record nested elapsed times around the original ImageNormalize call
  and the Matplotlib color lookup, summed over frames. Only the complete
  job includes FITS input, limit selection and context setup and exit.

Use the locked [Photutils environment](../development266/consumer/pyproject.toml)
with the Agg backend. Neither clock includes input download, imports for
the observer, a forced collection before each job or final validation.
This is a warm-process benchmark on one logical CPU. Run stock, another
unmodified stock control, prior Rastropy and current Rastropy. Use the
same release wheel in both accelerated configurations. Prior uses
Gaussian rendering for the guide or FITS acceleration for the detector
jobs and image limits for both. Current adds only image rendering.
Record versions, machine, source, input, binary and wheel hashes.

## Acceptance and schedule

Run one audit per configuration in a fresh interpreter to obtain peak
RSS and dispatch counts. Require restored bindings and no recorded
warnings. Every visit must agree with stock on all 28 guide observations
or on all cuts and full RGBA bytes including shape, dtype, strides and
writability. Require the expected [route counts](study.py) during the
audit. Retain uninstrumented wall and CPU measurements after validation.

After one complete unscored warmup in declaration order, use the
[paired schedule](../development275/schedule.py) for 24 guide rounds
and 16, 12 and 8 rounds at increasing detector sizes. Every set of four
balances positions and every directed adjacent pair. Use every round.
Compare each clock separately. Summarize wall times with medians and
compute stock/control, stock/current and prior/current ratios within
matched rounds. Bootstrap 10,000 resamples of those rounds with NumPy
default_rng(3542026), taking percentiles 2.5 and 97.5 of the medians.

Withhold both speed claims when the stock/control interval extends
outside 0.95 to 1.05. A gain requires a median above 1.05 and a lower
bound above one. A loss requires a median below 0.95 and an upper bound
below one. Only a stable full guide with lower bound at least 100 can
qualify the project. The other jobs have zero additional project weight.
