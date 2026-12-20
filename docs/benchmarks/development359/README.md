# How fast is the same jackknife call?

[All timings and intervals](REPORT.md) · [Experiment](METHOD.md) · [Proof and limits](PROOF.md) · [Download the interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development359/compare.html)

For **55,027 SDSS spectra**, the full analysis took **6.765 s with
Astropy**, **145.7 ms with earlier Rastropy** and **65.1 ms with the new
Rust calculation**. The paired ratio was 104.50× over Astropy and 2.24×
over the earlier Rust build. Across 283,225 spectra in 199 bins those
ratios were 58.55× and 1.58×. Only one of the three file jobs cleared
100×. None of these examples gets a vote in the
[ten-project score](../../workflow-timings.md).

<picture>
  <source media="(max-width: 640px)" srcset="../../../assets/sdss-files-mobile.svg">
  <img src="../../../assets/sdss-files.svg" alt="FITS to ECSV on 7,441, 55,027 and 283,225 spectra. Relative to Astropy, the new Rust build ran 25.50×, 104.50× and 58.55× as fast.">
</picture>

The blue bar shows stock Astropy. The green one shows the prior Rust
build, which processes one variance row at a time. The red one shows
the new version. Shorter is faster. Compare within rows. Each size
used a separate host with a single CPU. Each speedup compares the
blue and red bars using within-round ratios before taking the median.

## What runs in Rust?

```python
import numpy as np
from astropy import stats
import rastropy as rt

# A bounded example of the same calculation on a prepared array.
offsets = np.random.default_rng(9).normal(size=1024)
original = stats.jackknife_stats(offsets, np.std)
with rt.accelerate_jackknife(), rt.capture_dispatch() as calls:
    accelerated = stats.jackknife_stats(offsets, np.std)
print(calls)
```

Astropy allocates all samples, each missing one measurement. For 7,441
measurements this array alone takes 422 MiB. Rust computes the same
statistics in linear space. The earlier Rust build made one shortened
row and a separate vector of squared differences. The new build groups
four or eight independent deletions in a vector register. Each keeps
its own mean and the original reduction order. It still does quadratic
work for variance and standard deviation.

<picture>
  <source media="(max-width: 640px)" srcset="../../../assets/sdss-stats-mobile.svg">
  <img src="../../../assets/sdss-stats.svg" alt="7,441 observed residuals. Paired speedup for mean 529.55×, median 3172.07× and standard deviation 26.38×. Standard deviation took 206.98 ms in Astropy, 17.77 ms in prior Rust and 7.90 ms in the new build.">
</picture>

The mean and median algorithms stayed the same. Only the variance pass
in `np.std` and `np.var` changed. Small changes in the timings for the
other operations can reflect build and machine variation. A dot marks
a bar narrower than two pixels. In the interactive comparison, select
**Earlier Rust** to show only the two Rust builds on an expanded scale.

## Which benchmark should I use?

* **Already running Python**. The [hosted comparison](REPORT.md) times
  [the full analysis](../../../examples/sdss_jackknife.py) from FITS read
  through ECSV write, plus three separate calls on a prepared subset.
  It includes entering and leaving the scope. The 199-bin peak was
  567.8 MiB for stock, 228.5 MiB for prior Rust and 227.8 MiB for current.
* **Starting a script from the terminal**. The [launch study](../development358/README.md)
  includes imports and shutdown. It used the earlier Rust version.
  [Time the current version yourself](../../script-benchmark.md).
* **Comparing against a streaming alternative**. The [previous study](../development309/README.md)
  includes a loop over NumPy deletions. Its times use separate machines.

Use the locked 3.12 environment and check a small sample first. Other
statistics, large values, unsupported versions and other inputs can
[delegate to the dense reference](../../statistics.md#delete-one-jackknife).
These results cover selected measurements and failure cases. They do
not prove equivalence for all inputs or validate statistical coverage
of these intervals for spatially correlated observations.

## Reproduce the checks

From the root of a full clone, run the following without survey files.
Omit `--git` for a shallow clone without the measured revision.

```sh
export PYTHONPATH="$PWD/src:$PWD"
study=docs/benchmarks/development359
uv run --locked --python 3.12 python -B "$study/verify.py" --git
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/charts.py" --check
node "$study/check_chart.mjs"
uv run --locked --no-sync python scripts/benchmark_charts.py --check
uv run --locked --no-sync python -m pytest -q tests/test_jackknife.py tests/test_variance_charts.py
```

The verifier pins the raw [hosted job](https://github.com/BowangLan/rastropy/actions/runs/50566420647)
records, replays the balance and dispatch checks and rejects nine
alterations per size. The [independent local checks](independent.json)
used four lanes, while all three hosted jobs used eight for eligible bins.
They compare every variance with a separately materialized NumPy row.
With a local SDSS DR12Q superset, run
`uv run --locked --no-sync python -B "$study/run.py" . super "$PWD/Superset_DR12Q.fits" qualify`
to repeat that step. Compare the row digest across builds. The binary
digest is specific to the build.

The first [hosted attempt](https://github.com/BowangLan/rastropy/actions/runs/50566135863)
failed to locate the uv Python shared library for Rust unit tests and
collected no measurements. The corrected launcher reads the library
directory from Python. A separate local medium development trial
had variable stock timings. It informed no hosted estimates. The
[protocol](METHOD.md) specifies the fixed schedule and thresholds.
