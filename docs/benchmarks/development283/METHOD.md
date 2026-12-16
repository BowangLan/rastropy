# Transit search protocol

How much does reducing work on occupied and empty phase bins change
an actual transit search? Use the [Astropy BLS implementation](https://github.com/astropy/astropy/blob/v7.2.4/astropy/timeseries/periodograms/bls/bls.c)
and both astronomical workloads from the [prior study](../development278/METHOD.md).
Keep the [Lightkurve notebook](https://github.com/lightkurve/lightkurve/blob/3d79898eff31b261189bd936d4fad8d2f2e4610a/docs/source/tutorials/3-science-examples/exoplanets-identifying-transiting-planet-signals.ipynb)
as the selected project. ZTF is additional evidence about scale. It
adds no votes. Preserve the notebook's two search calls, their period
grids and the other cells, including plotting.

## Before timing

The [workflow](../../../.github/workflows/transit-grids.yml) uses one
independent job per dataset. The [launcher](measure.sh) builds two
optimized wheels for the same interpreter. Compare the current code
to [the previous commit](https://github.com/BowangLan/rastropy/commit/fdb60eb116cdbc8c78a0b860e0d1632a2abac100).
Require identical Rust sources outside `bls.rs`, Cargo inputs, build
script and transit scope. Use one logical CPU with one thread for
each numerical library. The two stock processes in a round run
without importing Rastropy. The two accelerated processes use the
same scopes with distinct native binaries.

Use the existing [driver](../development278/run.py) and its complete
source inventory. Its `sources` field includes the earlier shell
script, which is a historical dependency of the inventory. The
actual launcher is `development283/measure.sh`. Check its digest in
the job log. Exclude exploratory trials on individual kernels, the
first round of every job, compilation and acquisition. Run eight
complete paired rounds per endpoint. Every trial starts in a fresh
interpreter. Do not drop slow samples or restart failed comparisons.

* **Kepler-69** uses the saved MAST query and 17 hash-checked FITS
  products. Include all 17 cells, scope installation and exit,
  frontend work, rendering and observation capture. Check four pairs
  against the two stock results each round. Require matching
  observations, including all nine plots. Report both the complete
  notebook and the sum of cells 15 and 32. These two cells contain
  other work alongside the searches. Only the full notebook is the
  project endpoint. Preserve absolute paths in the strict within-job
  comparison. Record whether the new stock hashes match the prior
  hosted study.
* **ZTF DR24** uses 1, 8 and 32 light curves in overlapping prefixes
  of the same [survey selection](../../../benchmarks/transit_survey.py).
  The three cases contain 77, 1,253 and 4,144 usable visits. Include
  the conversion from magnitude, construction, periodogram with
  2,048 periods and five durations per star, peak selection, mask
  and fitted model. Check the original arrays, seven output arrays,
  fitted products, selected events, metadata, warnings and binding
  restoration. Exclude Parquet decoding and input preparation.
  Report peak process RSS separately from elapsed time.

Apply the [existing decision rules](../development278/report.py) to
each endpoint. Use the median of the eight per-round wall-time ratios
and 10,000 whole-round bootstrap resamples with seed 2782026 for a
95% percentile interval. The entire stock/control interval must lie
within [0.95, 1.05]. For a stable control call a gain when the median
exceeds 1.05 and the lower endpoint exceeds one. A regression needs
a median below 1/1.05 and an upper endpoint below one. A 100× result
requires a lower endpoint of at least 100. Other cases are inconclusive.
Do not combine measurements across machines.

## Reproduce

From a clean full Git checkout of the measured commit on Linux x86-64
with uv, Rust, curl and unzip, run the following commands. Use fresh
output directories with space for all capture files. `ZTF_FILE` can
point to an existing copy of the pinned survey file.

```sh
study=docs/benchmarks/development283
bash "$study/measure.sh" "$(mktemp -d)" kepler
bash "$study/measure.sh" "$(mktemp -d)" ztf
```
