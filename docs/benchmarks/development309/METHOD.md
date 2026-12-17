# Estimating redshift offsets in SDSS DR12Q

The [DR12Q paper](https://arxiv.org/abs/1608.06483) describes the
[SDSS visual inspection superset](https://data.sdss.org/sas/dr12/boss/qso/DR12Q/Superset_DR12Q.fits).
This experiment uses all 546,856 rows as input. It measures a new
analysis using the [Astropy jackknife example](https://docs.astropy.org/en/stable/api/astropy.stats.jackknife_stats.html)
and the [astroML standard deviation example](https://www.astroml.org/astroML-notebooks/chapter4/astroml_chapter4_Confidence_estimates.html).
A [supernova remnant study](https://academic.oup.com/mnras/article/532/1/1087/7697563)
also illustrates the use of this API in astronomy. These sources motivate
the method. This experiment makes no attempt to reproduce a paper's
scientific results. It adds no weight to the ten selected projects.

## Tasks

The [analysis script](../../../examples/sdss_jackknife.py) opens the
115,951,680-byte FITS file and selects objects with CLASS_PERSON 3 or 30,
Z_CONF_PERSON 3, ZWARNING 0 and positive finite pipeline redshift. Use
left-closed, right-open bins of visual redshift z with edges k/40. Keep
both unusually large and small discrepancies. In each bin with at least
two rows, calculate (Z_PIPE − z)/(1 + z) and estimate its mean, median
and population standard deviation using Astropy's delete-one jackknife
at the default 95% confidence level. Write estimate, bias, standard
error and both endpoints for each statistic to a new ECSV file.
This is a diagnostic. The visual and pipeline redshifts can be related,
row resampling does not model shared calibration or spatial dependence
and the median is nonsmooth. Nominal interval coverage is unverified.

| Tier | Visual z | Rows | Nonempty bins used | Dense resample bytes per statistic across bins | Prepared rows |
|---|---|---:|---:|---:|---:|
| Medium | [2.25, 2.275) | 7,441 | 1 | 442,888,320 | 1,573 |
| Large | [2.2, 2.4) | 55,027 | 8 | 3,033,088,000 | 3,067 |
| Super | [0, 5) | 283,225 | 199 | 7,787,591,696 | 7,441 |

The total byte count sums 8 n (n − 1) separately for each bin. All
sizes have a largest bin of 7,441. One bin is live at a time.
The three additional cases time a public estimate for each statistic
on prepared residuals with z from 2.25 up to 2.255, 2.26 or 2.275,
respectively. These are nested samples of real data. No rows are generated.

## Timing

Use the locked Python 3.12.16 build on Linux x86-64. Pin all processes
to the same logical CPU on a runner, one runner per tier.

* Stock and control each run unmodified Astropy in their own process.
* Stream is an explicit alternative for these float64 residuals. It
  applies NumPy's statistic after each `np.delete` and keeps only the
  estimates. It computes the same bias and confidence interval.
* Current uses one release wheel and enters and exits
  `accelerate_jackknife()` once per public prepared call or survey
  analysis. Reads, cuts and ECSV export stay with Astropy and NumPy.

Use one warmup per case and arm with routing checks. Next run 16, 12
or 8 paired rounds in [balanced four-process order](../development275/schedule.py).
Every timed visit runs one survey, then mean, median and standard
deviation. Use 64 calls for current prepared means and medians, four
for the current medium standard deviation and one for everything else.
Divide the elapsed time by the call count. Include scope overhead on
every accelerated call. Retain all observations, check every batch
member and run without dispatch tracing during timing. Exclude process
startup, imports, download, output checks and file deletion. Reads
use a warm local file cache. Exports include file close without fsync.
Report wall-clock time with CPU time and cumulative peak RSS recorded.
RSS includes setup and checks. A worker's later peaks include its survey.

Require exact agreement with the first stock run, including the table's
column values and dtypes, metadata, ECSV bytes and all five float64
values in a prepared result. Check unchanged prepared input and file,
module restoration, warnings, source hashes, runtime and native routing.
Stop on failure. The recorded timing summaries cannot prove how a
machine executed a command or recover original observations from hashes.

Use medians of paired per-call wall ratios and 10,000 whole-round
bootstrap resamples (NumPy seed 2842026). Require the 95% percentile
interval for stock/control inside [0.95, 1.05]. Under a stable control
a gain requires a median above 1.05 and lower endpoint above 1. A loss
requires a median below 0.95 and upper endpoint below 1. Otherwise
report inconclusive. A 100× result additionally requires the lower
endpoint at or above 100. These intervals assume exchangeable rounds,
with no adjustment for multiple tests or host variation.

## Independent run

Use a clean clone, uv, Rust, a C compiler and curl. For a local cached
input, set `SDSS_SUPERSET` to its path. The runner checks SHA-256.
Reserve at least 3 GiB of available RAM and space for the build and FITS
file. Use separate fresh output directories.

```sh
for tier in medium large super
do
    out=$(mktemp -d)
    bash docs/benchmarks/development309/measure.sh "$out" "$tier"
done
```
