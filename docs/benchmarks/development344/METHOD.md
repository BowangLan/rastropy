# Copying spectrum maps in Gammapy’s H.E.S.S. spectrum tutorial

Use [the original tutorial and four observations](../development292/inputs.json)
and the [locked packages](../development292/consumer/uv.lock). Repeat the
[previous study](../development341/METHOD.md) with a new comparison and
the same nested clock on `Datasets.slice_by_energy`. Each of eight
jobs builds a release wheel on Linux, pins its processes to one logical
CPU and limits numerical threads to one. Each visit runs in its own
interpreter and empty directory with offline data and a noninteractive
plotting backend. Use the balanced [orders](../development320/run.py)
once for warmup and again for measurement. No exclusions or retries
based on timing.

* A and B use original Gammapy 2.2 and Astropy 7.2.4 without Rastropy.
* C uses shared covariance, batched sensitivity, flux points, joint
  spectrum fits, batched WStat, region copies and WCS copies.
* D sets `accelerate_gammapy_regions(maps=True)` on that same build. The tutorial
  keeps its own calls and all geometry, WCS and fit objects.

The primary clock sums 107 statement times plus scope entry and exit.
It includes reading and writing products. Exclude setup, out-of-band
observations, final plot encoding and verification. Separately report
the two flux estimators (clock entries 72 and 105), and the sum of their
41 energy slices. These are nested observations within the same visit.
No extra project votes. Record elapsed and process CPU nanoseconds,
and process peak RSS including checks.

Require equal observed state at all 19 checkpoints, including recorded
aliases, both fit statistics, warnings, streams, eight rendered plots
and five normalized products within each host. Compare the individual
WStat, covariance, grid and joint fit dispatch counts between C and D.
Require native region and WCS component copies for C and D, map copies
only for D. Restore the patched methods and check the copy registry.
A failed check disqualifies the comparison.

Use the median of within-host elapsed ratios with a percentile bootstrap
of 10,000 samples of eight whole hosts from NumPy default_rng(3172026).
Require the entire 95% stock repeat interval to stay within 0.95–1.05.
An unstable control withholds speed claims. Call a comparison faster if
the median exceeds 1.05 with a lower bound above one, slower if it falls
below 0.95 with an upper bound below one and inconclusive otherwise.
A 100× vote needs a lower bound above 100 on the full tutorial.

## Standalone map measurements

After the primary clocks, take the first energy bin of each of the
four real count maps. Warm the WCS with one pixel conversion. Copy
these four maps in batches totaling 256, 2,048 and 16,384 calls to
`RegionNDMap.copy()`. A and B are stock. C enables region and WCS
copies. D adds map support to C. Include dispatch accounting, scope
entry, exit and allocations. Keep the last four results per batch.
Check their values, storage independence, sky coordinates, units,
WCS, axis nodes and behavior under mutation. Require one map dispatch
per call in D alone. Compare post-mutation checksums across visits.
Report elapsed and CPU with the same thresholds as the tutorial.

The three sizes measure request volume on the same four observations.
They do not represent increasingly large maps or additional project
votes. The figure for D versus stock includes WCS acceleration.
Only D versus C isolates the new map option.

## Replay

Use uv, Rust, curl and unzip on x86-64 Linux. Run the following on
each host at the measured revision with a different slot from 0 to 7.
To reuse verified inputs set CRAB_INPUTS to their absolute directory.

```sh
bash docs/benchmarks/development344/measure.sh 0 "$(mktemp -d)"
```
