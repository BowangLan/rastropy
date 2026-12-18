# CCDProc guide and missing detector errors

Use the [locked consumer](../development267/consumer/uv.lock), the
[31 upstream guide statements](https://github.com/astropy/ccdproc/blob/f078a443076ad87ba4bf9250d525f0c9ff68c3cf/docs/reduction_toolbox.rst#L39-L339)
and the [existing observer](../../../benchmarks/ccd_reduction.py).
Only the complete guide including both cosmic ray methods represents
this project. In the last example negative counts lead to missing
standard deviations during gain, dark and flat corrections.

For separate operation measurements, take overlapping cuts of Palomar
[Large Format Camera exposure ccd.043.0.fits](https://zenodo.org/records/3254683).
Subtract the last 32 columns' row bias with CCDProc and keep the
overscan. Use CCDProc to estimate errors with a gain of 1.1 electrons
per ADU and 5 electrons read noise. Preserve its NaNs. Measure two
public Astropy calls on the resulting frame independently, including
all data and uncertainty arithmetic.

* `source.multiply(gain)` applies a scalar gain with units.
* `source.subtract(model)` removes a fixed image made from column
  medians. Treat the model as exact for timing. Real analyses may
  need to propagate its errors and covariance.

| Case | Shape | Missing errors | Rounds | Calls per case and visit |
|---|---|---:|---:|---:|
| Guide | Upstream | varies by statement | 32 | 3 |
| Medium | 512 × 544 | 14,156 | 16 | 5 |
| Large | 1536 × 1568 | 42,547 | 12 | 3 |
| Super | 4128 × 2080 | 141,300 | 8 | 1 |

## Protocol fixed before timing

Four isolated processes run sequentially on one logical CPU with
single-threaded libraries. Two unmodified stock processes never import
Rastropy. The [prior revision](https://github.com/BowangLan/rastropy/commit/1fc651292d187f7505b0443cd029a65f8fdf4bc2)
and candidate both use release wheels built on the measurement host.
Both open `accelerate_uncertainties()` and also `accelerate_ccdproc()`
for the guide. Include scope entry and restoration in wall and CPU
time. Include the guide observer. Exclude downloads, FITS reads,
preparation, imports, tracing, collection and separate operation checks.
Record cumulative peak RSS including setup and observations.

Require identical hashes of output arrays, recorded state and matching
warnings on every call, including one traced warmup visit per process.
Check bindings, dispatch counts and input fingerprints. Use the
[balanced schedule](../development275/schedule.py) and the
[paired estimator](../development284/analysis.py). Within each round
average calls for each process before dividing. Report the median of
paired ratios and a 95% percentile interval from 10,000 resamples of
whole rounds with seed 2842026. Require the stock to stock interval
inside [0.95, 1.05]. Call a gain only above 1.05 with lower bound over
one and a regression below 0.95 with upper bound under one. A 100× vote
requires a lower bound of at least 100 on the full guide. Retain
inconclusive cases and unstable controls.

Run `bash docs/benchmarks/development313/measure.sh "$(mktemp -d)" guide`
in a full Linux checkout with Rust and uv. Substitute `medium`, `large`
or `super` for the Palomar cases. The optional `LFC_FRAME` variable can
point at the original checked FITS file.
