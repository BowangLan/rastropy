# What if I run my script only once?

[Timing report](REPORT.md) · [How to time your own script](../../script-benchmark.md) · [Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development358/compare.html)

The largest jackknife analysis took **24.04 s with Astropy and 1.09 s
with Rastropy**. The map script spent almost the same time with either
implementation. Each pair includes Python startup, imports, reading the
same 546,856-row SDSS DR12Q catalog, calculation, output and shutdown.

<picture>
  <source media="(max-width: 640px)" srcset="scripts-mobile.svg">
  <img src="scripts.svg" alt="Time from Python launch to exit. Astropy and Rastropy, respectively. 20 sky maps 0.253 s vs 0.242 s, 1.04×. Jackknife · 1 bin 1.138 s vs 0.607 s, 1.87×. Jackknife · 8 bins 8.528 s vs 0.766 s, 11.14×. Jackknife · 199 bins 24.043 s vs 1.093 s, 21.94×.">
</picture>

**Shorter is faster.** Compare within each row. Each case has a separate
host, so different rows cannot isolate the effect of changing sample size.
The two stock measurements agree within the [prespecified limits](METHOD.md)
in all four cases. We require a paired ratio over 1.05 and a lower 95%
interval endpoint above one to call a gain. The map ratio of 1.04 falls
below that threshold. All output fingerprints matched across 300 processes.

## Which code changes?

The original [map script](../../../examples/sdss_redshift_maps.py) uses
Astropy for all 20 images. The launcher routes header copies and removal
of table metadata to Rust. Both runs still histogram the same 431,105
selected spectra and write FITS images with Astropy.

```sh
uv run --locked --python 3.12 python examples/sdss_redshift_maps.py "$PWD/Superset_DR12Q.fits" stock
uv run --locked --python 3.12 python -m rastropy --scope fits-header-copies --scope fits-header-edits \
  examples/sdss_redshift_maps.py "$PWD/Superset_DR12Q.fits" accelerated
```

The [redshift script](../../../examples/sdss_jackknife.py) computes
`stats.jackknife_stats` for the mean, median and standard deviation of
the residuals in each bin. Astropy creates an array of all delete-one
samples for each call. [Rust](../development309/PROOF.md) computes each
row statistic in linear space. Both use the same interval calculation.
The measured [revision](https://github.com/BowangLan/rastropy/commit/3101479c3d841a9a0bc617160906099b3e6989fa)
predates the [parallel variance work](../development359/METHOD.md).

```sh
uv run --locked --python 3.12 python examples/sdss_jackknife.py "$PWD/Superset_DR12Q.fits" stock.ecsv --tier super
uv run --locked --python 3.12 python -m rastropy --scope jackknife \
  examples/sdss_jackknife.py "$PWD/Superset_DR12Q.fits" accelerated.ecsv --tier super
```

These examples use distinct output names for convenience. The timed
runner uses identical output names in separate fresh directories. Set
`--tier medium` or `--tier large` for the other samples.
The [script guide](../../script-benchmark.md) explains output isolation
and gives a command that runs the comparison for you.

## Verification

The four raw JSON files contain all measured clocks and the unscored
traces. [Pinned digests](pins.json) match the raw report SHA-256 values
in [the hosted jobs](https://github.com/BowangLan/rastropy/actions/runs/50564664164).
To recheck schedules, clock ratios, bootstrap intervals, dispatch counts,
output digests, the report and all figures, use the following from the
repository root with the locked environment. No survey download is needed.

```sh
export PYTHONPATH="$PWD/src:$PWD"
study=docs/benchmarks/development358
uv run --locked --python 3.12 python -B "$study/verify.py"
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/charts.py" --check
```

To recheck the actual stock files, download the
[original catalog](https://data.sdss.org/sas/dr12/boss/qso/DR12Q/Superset_DR12Q.fits)
and run `uv run --locked --no-sync python -B "$study/check_outputs.py" "$PWD/Superset_DR12Q.fits"`.
This executes each stock program once, then checks the content hashes from
the [map](../development357/README.md) and [jackknife](../development309/README.md)
experiments as well as directory fingerprints from this one. Equality
on these runs does not prove all possible inputs, intermediate state
or failure behavior agree.

To repeat the benchmark on Linux, run
`bash "$study/measure.sh" medium /tmp/medium-sdss` from a clean checkout of
the measured revision. Use a new destination for each case and substitute
`maps`, `large` or `super` as needed. The clock excludes download, compilation
and output checks. The [warm map](../development357/REPORT.md) and
[warm uncertainty](../development309/REPORT.md) results use other hosts.
Subtracting them would give a misleading estimate of interpreter overhead.
