# Timing the WISE history replay

Follow the [science plan](METHOD.md). Run one job on Linux x86-64
with the [published full wheel](../../releases/preview-20261221-c4cadf2/builds.json),
CPython 3.12.16, Astropy 7.2.4 and NumPy 2.5.5. Pin a single logical
CPU and the existing one-thread environment. Use one fresh process
per visit to the benchmark. Record the Git revision, source and
binary hashes, actual hardware, CPU and elapsed nanoseconds and
peak resident memory, including interpreter and input setup.

## Work being compared

Start with identical prepared visits from all 582 pairs in memory.
Include the input checks, fitting both bands at every usable update,
estimating the baseline, checking each visit against it, deciding
which updates to flag and writing all decisions to a new local CSV.
End after closing that file. No explicit disk flush is requested.

1. Use Astropy's `bayesian_blocks` throughout.
2. Change only its import to `rastropy.stats`.
3. Keep the original Astropy import. Enter one
   `rt.accelerate_bayesian_blocks()` scope around the history fits.

Record the **fit stage**, including checking the prepared inputs,
the Python history loop and any scope entry and exit. Record
**review** and **writing** separately. Exclude process startup,
imports, loading the original prepared data, archive checks,
photometric preparation, simulation, statistical analysis, output
comparison and reporting. These timings describe the replay of the
alert decisions. A live survey must also account for the latency
of collecting and preparing observations.

Before timing, run all three approaches without clocks under
detailed checks, starting with stock Astropy. Also record the
single-block decision rule without clocks. Require all implementations
of the Bayesian Blocks rule to agree on every edge, layout,
decision, file byte, fitted baseline and input state. Require that
every intended accelerated fit uses Rust in the detailed runs.
Retain exact inputs, per-visit answers and counts. The two baseline
rules need not agree with one another.

## Pairing and uncertainty

Use six arms, Astropy, direct and scoped calls, plus an independent
repeat of each. Warm each arm once in a fresh process and exclude
the warm-ups. Measure two blocks of six rounds each. With
`random.Random(8142026)`, shuffle the six arms, visit indices at
offsets 0, 1, −1, 2, −2, 3 modulo six starting at each of the six
positions, then shuffle the rounds in that block. Continue the
same generator for the next block. Each arm occupies every position
and every ordered pair of distinct arms occurs once in adjacent
positions within a round per block. Preserve every attempt. No
timing retries, exclusion of outliers or automatic replacement of
an inconvenient machine.

The primary comparison is the paired ratio of **Astropy to direct
Rastropy total CPU time**. Report both ways of calling Rastropy,
along with elapsed time and the fit stage. Use the
[paired calculation](../record_checks.py) for 10,000 resamples of
whole rounds with replacement, NumPy seed 8142026, linear 2.5th and
97.5th percentiles of median ratios and paired time savings. Report
the separate medians and process memory. Withhold the ratio whenever
either primary-to-repeat 95% interval extends outside [0.95, 1.05].
For a stable measurement require a speedup above 1.05 and a lower
bound above one. Require an upper bound below one and a ratio below
0.95 for a slowdown. Otherwise report inconclusive. Require the lower
bound to reach 100 for the 100× threshold. This comparison measures
variation on one machine. It cannot establish how often a given
speedup occurs on other surveys or machines.
