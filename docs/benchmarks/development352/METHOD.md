# Testing the return trip in celestial mosaics

[Workflow](../../../.github/workflows/m17-roundtrip.yml) ·
[Driver](run.py) · [Worker](worker.py) · [Reference](../development311/METHOD.md)

Use the original [Reproject mosaicking guide](https://github.com/astropy/reproject/blob/642008f8454b7dc93a494b07650ea571b086d18a/docs/mosaicking.rst#L17-L305)
and [verified 2MASS images of M17](../development269/inputs.json).
Run two, four and all eight exposures as in the preceding study.
The primary outcome is the eight-image guide clock. It covers local
input access, sky coordinates, output WCS construction, all three
mosaics, background matching, rendered plots and scope entry and exit.
It excludes process startup, harness imports, populating the local
cache and final verification. The two smaller jobs use the same
two-pass reductions and sizes as before. A second outcome is the
first coadd in each job, including projection, round-trip validation,
sampling and accumulation. The final background-matched pass exercises
the cache. Both pass times are nested in the job.

## Arms and schedule

All runs use the [locked environment](../development269/consumer/uv.lock),
Linux x86-64, CPython 3.12.16, Astropy 7.2.4, Reproject 0.21.0, one
logical CPU and one numerical thread. Use a fresh interpreter for every
arm and visit. Disable cyclic garbage collection inside the outer clock.
Run the existing [schedule](../development275/schedule.py) with one
unscored warmup in ABCD order and two balanced blocks of four rounds.
Record every visit. Run each size on one host.

* A and B use the original packages with no Rastropy import.
* C uses the previous WCS header, projected grid, interpolation and
  repeated mapping settings, with a 256 MiB cache and one worker.
* D adds only `bounded_roundtrip=True` to C. Both accelerated arms
  use the same release wheel. The switch applies to the return test
  in Reproject. The original forward coordinates feed the sampler.
  Require the bounded test to cover at least 500,000 positions per
  exposure on average. Check the exact count against warmup on
  every visit. Both accelerated arms must have identical cache
  behavior and sampling counts.

## Evidence and decision

Verify the [existing scientific records](../development290/README.md)
for all arms. Check observed arrays, WCS headers, plots, warning
records, requests, streams and random state through the unchanged
[observer](../../../benchmarks/m17.py). Warmups also record dispatch.
Reject a run on drift or failed restoration. No timing exclusions or
automatic replacement trials.

Compute the median stock/repeat, stock/D and C/D ratios across the
eight within-round pairs. Report the 2.5 and 97.5 percentiles of
10,000 resampled medians using NumPy default_rng(3112026). Withhold
both claims if the stock repeat interval extends outside 0.95–1.05.
A speed gain requires a median above 1.05 and lower limit above 1.
A slowdown requires a median below 1/1.05 and upper limit below 1.
Report median elapsed time and process CPU and highest RSS including
setup. Only the full eight-exposure guide can contribute a project vote.
A qualifying 100× result requires its lower limit to reach 100.
