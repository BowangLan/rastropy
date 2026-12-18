# Copying WCS metadata in Gammapy’s H.E.S.S. spectrum tutorial

Use [the original tutorial and four observations](../development292/inputs.json)
and the [locked packages](../development292/consumer/uv.lock). Repeat the
[previous study](../development338/METHOD.md) with a new comparison and
the same nested clock on `Datasets.slice_by_energy`. Each of eight
jobs builds a release wheel on Linux, pins its processes to one logical
CPU and limits numerical threads to one. Each visit runs in its own
interpreter and empty directory with offline data and a noninteractive
plotting backend. Use the balanced [orders](../development320/run.py)
once for warmup and again for measurement. No exclusions or retries
based on timing.

* A and B use original Gammapy 2.2 and Astropy 7.2.4 without Rastropy.
* C uses shared covariance, batched sensitivity, flux points, joint
  spectrum fits, batched WStat and region copies.
* D adds `accelerate_wcs_copies()` on that same build. The tutorial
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
Require native region copies for C and D, native WCS component copies
only for D. Restore the patched methods and check the copy registry.
A failed check disqualifies the comparison.

Use the median of within-host elapsed ratios with a percentile bootstrap
of 10,000 samples of eight whole hosts from NumPy default_rng(3172026).
Require the entire 95% stock repeat interval to stay within 0.95–1.05.
An unstable control withholds speed claims. Call a comparison faster if
the median exceeds 1.05 with a lower bound above one, slower if it falls
below 0.95 with an upper bound below one and inconclusive otherwise.
A 100× vote needs a lower bound above 100 on the full tutorial.

## Standalone WCS measurements

After saving each tutorial result and peak RSS, use the four live counts
maps in observation order. Warm each WCS with `pixel_to_world(0, 0)`.
Time the same `[w.deepcopy() for w in systems]` loop for 256, 2,048
and 16,384 copies. Include entry and exit once per batch and collect
garbage beforehand. Retain only the last quartet. A and B are unmodified
Astropy. C uses the earlier `accelerate_frame_copies()` by itself. D uses
only `accelerate_wcs_copies()`. Check one Rust component dispatch per
copy in D. Compare the last four headers and three sky positions each,
mutate the copied reference pixels, and compare the source and mutated
header hashes across arms. Run the same host analysis per size. These
are increasing request counts over four observed projections, with no
extra votes or independent observations. The ordered batches include
allocator warmup effects. They do not measure the cost of loading images.

## Replay

Use uv, Rust, curl and unzip on x86-64 Linux. Run the following on
each host at the measured revision with a different slot from 0 to 7.
To reuse verified inputs set CRAB_INPUTS to their absolute directory.

```sh
bash docs/benchmarks/development341/measure.sh 0 "$(mktemp -d)"
```
