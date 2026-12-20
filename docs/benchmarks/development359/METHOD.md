# SDSS jackknife variance and complete redshift summaries

Does computing several independent leave-one-out rows together improve a
whole analysis? Use the [DR12Q analysis, cuts and prepared samples](../development309/METHOD.md)
unchanged, with the [same worker](../development309/run.py) and public
[example](../../../examples/sdss_jackknife.py). This study adds no votes
to the ten selected projects. The catalog has 546,856 spectra before cuts.
No replicated or synthetic rows enter the estimates.

| Tier | Selected | Bins | Deletions for a prepared call | Squared deviations in the file job |
|---|---:|---:|---:|---:|
| Medium | 7,441 | 1 | 1,573 | 55,361,040 |
| Large | 55,027 | 8 | 3,067 | 379,136,000 |
| Super | 283,225 | 199 | 7,441 | 973,448,962 |

Use a separate Linux x86-64 machine per tier. Pin all measurements on
each machine to one CPU and set numeric worker counts to one. Compile
both release wheels with the same compiler and interpreter. Run the
following arms sequentially in four persistent, isolated interpreters.

1. Original Astropy 7.2.4 with NumPy 2.5.5 and Python 3.12.16.
2. A separate copy of the stock process to check variability.
3. [Prior Rastropy](https://github.com/BowangLan/rastropy/commit/3101479c3d841a9a0bc617160906099b3e6989fa)
   using a reusable row and a vector of squared differences.
4. Current Rastropy using groups of four or eight rows on supported
   processors, with the prior scalar code for small bins or unsupported CPUs.

For both wheels enter and exit `accelerate_jackknife()` once per
prepared call or file job. Keep imports and process startup outside the
clock. In each visit read the local FITS file, compute all three estimates
in each qualifying bin and write a fresh ECSV file, including close and
excluding fsync. Then time prepared calls on the separate nested samples,
in mean, median and standard deviation order. Use 64 calls per timed
prepared mean or median in each wheel and four per medium standard
deviation in each wheel. All other batches contain one call. Normalize
wall times by actual batch count. Record process CPU time and cumulative
peak RSS too. Peaks include setup, previous cases and checks.

Before timing, compute each variance row independently using
`np.var(np.delete(x, i))` in a separate process and compare its bytes to
the new wheel. In every arm run one unscored warmup per case, tracing
dispatch in the two wheels. Require exact agreement for scalar types
and bytes, both interval endpoints, interval layout, all ECSV bytes,
table column bytes and dtypes, and metadata. Check prepared input,
reference restoration, warnings, host, binary and file digests. Require
the same output fingerprint for every visit and every repeated call.
Do not discard observations, time tracing, include output checks in the
timings or retry noisy results.

Use 12 paired rounds from three blocks of the
[balanced schedule](../development275/schedule.py) with seed 2752026.
Report medians of times and within-round ratios. Use 10,000 whole-round
bootstrap samples with seed 2842026 and percentile 95% intervals.
Withhold both speed comparisons when the full stock/repeat interval
does not fit within 0.95 to 1.05. A gain requires median above 1.05 and
lower endpoint above one. A loss requires median below 0.95 and upper
endpoint below one. Otherwise report no clear change. Interpret each
comparison on its host, with no extrapolation to other workloads.

From a clean checkout with history, run
`bash docs/benchmarks/development359/measure.sh medium /tmp/sdss-medium`.
Repeat with large and super in fresh directories. To use a previously
downloaded file, set `SDSS_SUPERSET` to its absolute path. The launcher
checks its SHA-256 either way.
