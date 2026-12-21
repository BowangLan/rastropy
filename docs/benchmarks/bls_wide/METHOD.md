# Does wider CPU vectorization help a ZTF eclipse search?

We want to spend the time saved on more stars. This experiment tests
one change inside the existing fast box least squares (BLS) calculation.
It does not select new candidates, tune a detection rule, or time a
survey. [Why these stars and grids](../../research-priorities.md) ·
[Observations, caveats and data credits](../keller_sample/README.md) ·
[Conditions for safe rejection](PROOF.md)

## First check across both frequency ranges

Use all 33 systems in the existing order. For each short and long
frequency grid in [the Keller example](../../../benchmarks/keller_bls.py)
retain 8,192 indices, including both endpoints. With `N` the original
count, index `j` is `floor(j (N − 1) / 8191)`. Use integer arithmetic
for indices and the original binary64 expression for frequency and
period. Keep all durations and ten bins per minimum duration.

Run all four combinations of likelihood or depth signal-to-noise and
unit weights or the reported magnitude errors. Each pass comprises
**264 searches and 2,162,688 period evaluations**. These subsequences
are for comparing implementations. Their peaks do not measure the
recovery at the published spacing. No timing from this sample is a
time for the complete 428,950,215-period grid per setting.

## Keep the outputs fixed

Compare the original Astropy 7.2.4 wheel, the ordinary Linux x86-64
AVX2 build and the same source compiled for an AVX-512F trial.
Require the same versioned NumPy and Astropy reference binaries as
in the [score study](../bls_objective/METHOD.md). Compile both wheels
with Rust 1.100.1, the locked dependency set and ordinary release
settings. Only the trial build has `--cfg rastropy_bls_wide_trial`.
It counts the number of dense trial periods that used the new path,
adding the worker total after completing each chunk. Include the
cost of this instrumentation.

Use three separately allocated Linux x86-64 runners. Publish the
hardware status of every runner. On machines without AVX-512F, record
the unavailable feature and omit speed measurements. Check Rust
unit tests on eligible machines with the vector checks required.
Run an untimed Astropy pass in a clean process with no Rastropy
installation on the search path. Compare each subsequent pass with
that reference before accepting the result. Refuse the comparison
on warnings, delegation, unexpected counts, unexpected layouts or
aliasing, mutated inputs, changed Astropy bindings, or any mismatch
in the bytes of any of the eight returned arrays, the first winning
index or the selected observations. A no-fit position would require
separate handling of undefined fields. Require finite results here.

## Measure only the change in Rust

One logical CPU, one worker, no network in the worker. Start with
the model and period and duration arrays ready. Include entering and
leaving the scope, calling `model.power`, finding the first maximum
and forming the transit mask. Exclude imports, constructing grids,
verification and I/O. Sum the individual call times. Record CPU time,
elapsed time and process peak memory. The primary clock is CPU time.
Timing compares the two Rust paths. Astropy is the correctness reference.

Each timed process runs all four settings. Use one warm-up per arm
then eight rounds following the existing [balanced order](../development275/schedule.py)
with a primary and repeat process for each build. Keep every launch.
Never replace a slow round. Preserve partial records on failure.

Per host, use the [paired comparison](../record_checks.py) with
10,000 matched round resamples and seed 3802026, summing all four
settings before the main comparison. A repeat interval outside
0.95–1.05 withholds the corresponding ratio. Require a median
ratio above 1.05 and a 95% lower bound above 1. The separate settings
are checks for regressions. Mark a slowdown for a stable median
below 0.95 with upper bound below 1. Measure complete searches only
after at least one eligible host shows a stable overall gain,
no eligible host shows a stable slowdown overall or by setting,
and all correctness checks pass. Unavailable hardware is not evidence
of a gain. Report instability and all eligible hosts.

The candidate stays disabled in ordinary builds during this first
study. A default change needs a separate full-grid comparison against
the original answers. New API coverage is outside this experiment.
