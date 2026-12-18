# Fitting a shared source normalization with Gammapy

[Interactive comparison](compare.html) · [Raw timing summary](REPORT.md) ·
[Tutorial protocol](METHOD.md) · [Scaling protocol](SCALING.md) · [Parity](PROOF.md)

Shorter bars mean less time. Each row has its own scale. Compare the
first and last bars for the effect of all options together. Compare
the middle and last bars to isolate `minuit_batch=True`.
Ratios are the median of paired speedups. Dividing the displayed
median times can give a different number.

The full H.E.S.S. Crab spectrum tutorial took **100.79 s with Gammapy
and Astropy** and **9.87 s with Rastropy**. That’s **10.21× as fast**
across eight hosts (95% interval 9.44–10.77×). **Prior** shows the same
Rastropy build with Minuit batching off.

<picture>
  <source media="(max-width: 640px)" srcset="tutorial-mobile.svg">
  <img src="tutorial.svg" alt="Gammapy with Astropy, prior Rastropy and Rastropy with Minuit batching. Full tutorial 10.21×, both estimators 16.47×, 132 Minuit fits 8.78×, energy slices 0.94× with no clear gain.">
</picture>

The two estimators include all 132 fits and 41 energy slices. Turning
on batching reduced fit time from **1.310 s to 1.131 s** (1.18× as fast
as Prior). The full tutorial gained only **1.5%** over Prior, below the
study’s 5% threshold. Energy slicing showed no clear gain over stock.

**What changed in `fit.optimize()`?** Gammapy evaluates each observation
separately. At each eligible trial value, Rastropy sends all observations
through [Rust](../../../rust/src/wstat.rs) together, keeping each spectrum’s mask
and summation order. Minuit still picks the next value. Use a fresh
fitter and fresh spectra for each run because fitting changes the model.

This example uses four synthetic spectra from the repository.

```python
from gammapy.modeling import Fit
from examples.gammapy_minuit import observations
import rastropy

fit, spectra = Fit(), observations()
original = fit.optimize(datasets=spectra)

fit, spectra = Fit(), observations()
with (
    rastropy.accelerate_gammapy_covariance(shared_model=True),
    rastropy.accelerate_gammapy_fits(minuit_batch=True),
):
    accelerated = fit.optimize(datasets=spectra)
```

<picture>
  <source media="(max-width: 640px)" srcset="fits-mobile.svg">
  <img src="fits.svg" alt="Standalone Fit.optimize with 27 energy bins. Rastropy was 6.46× as fast on 4 spectra, 5.29× on 32 spectra and 6.01× on 256 spectra.">
</picture>

The timed standalone fits use four observed spectra and repeat them for
the larger sizes. At 256 spectra, one fit took **4.341 s** with Gammapy
and Astropy, **0.808 s** with Rastropy’s earlier WStat and covariance
options, and **0.722 s** with batching. These timings include scope costs.

[Run the example](../../scripts.md#fitting-a-shared-source-normalization) ·
[Switch baselines](compare.html) ·
[See all timings](REPORT.md) ·
[Check parity and limitations](PROOF.md)

## Checking the measurements

In the repository root with the locked environment installed, run the
following commands. The history check needs both measured commits.
Omit `--git` in a shallow checkout.

```sh
export PYTHONPATH="$PWD"
study=docs/benchmarks/development351
uv run --locked --no-sync python -B "$study/verify.py" --git
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/charts.py" --check
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
```

The [manifest](digests.json) covers eight matched tutorial records,
three scaling records, the local pilot, two compressed traces, their
summary, the upstream fixture digests and the shared test outcomes.
The verifier also rejects 400 altered tutorial records and 12 changes
to standalone fit records. It checks the recorded source files at
[the tutorial revision](https://github.com/BowangLan/rastropy/tree/94d2fb8f83d00f3e57d859bc378b71c3f2b6dc6d)
and [the scaling revision](https://github.com/BowangLan/rastropy/tree/87d66be5d4115a5cb6977f5cc4c468f407c40682).

To repeat a timed visit on Linux, use the appropriate revision in a
clean checkout. Run `bash "$study/measure.sh" 0 "$(mktemp -d)"` for
tutorial slot 0 through 7 or `bash "$study/scaling.sh" 32 "$(mktemp -d)"`
for 4, 32 or 256 spectra. Each script builds and isolates a release
wheel with uv and Maturin, downloads the pinned public inputs and
selects one CPU. Fresh records have new identities. Keep them separate
from the validated archive.

## Checking the installed Gammapy tests

These commands download and hash the [eleven public files](fixtures.json)
used by the three test modules. The temporary header plugin lets
Gammapy load its original pytest configuration. It leaves the locked
environment intact. Build the local release extension first.

```sh
study=docs/benchmarks/development351
consumer=docs/benchmarks/development292/consumer
uv sync --locked --project "$consumer" --python 3.12.16
py="$PWD/$consumer/.venv/bin/python"
out=$(mktemp -d)
uv pip install --python "$py" --target "$out/headers" --no-deps pytest-astropy-header==0.2.2
export PYTHONPATH="$out/headers:$PWD/src:$PWD" GAMMAPY_DATA="$out/fixtures"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 MPLBACKEND=Agg
"$py" -sB "$study/upstream.py" fetch
for role in stock scoped; do
    "$py" -sB "$study/upstream.py" "$role" "$out/$role.json"
    cmp "$study/suite.json" "$out/$role.json"
done
"$py" -sB -m pytest -q tests/test_gammapy_*.py tests/test_wstat_reduction.py
```

## Recording every trial in the tutorial

Use a Linux checkout with the same release extension, pinned consumer
and the two environment variables `py` and `study` from the preceding
commands. The audit records full objectives separately from the timed
runs. Each arm needs an empty working directory for its products.

```sh
root=$PWD
audit=$(mktemp -d)
export GAMMAPY_DATA="$audit/inputs" MPLBACKEND=Agg PYTHONHASHSEED=0
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1 SOURCE_DATE_EPOCH=1483228800 TZ=UTC
"$py" -B -c 'from docs.benchmarks.development320.run import download; from pathlib import Path; import os; download(Path(os.environ["GAMMAPY_DATA"]))'
cpu=$("$py" -c 'import os; print(min(os.sched_getaffinity(0)))')
for arm in stock current; do
    mkdir "$audit/$arm"
    (cd "$audit/$arm" && env -u PYTHONPATH taskset -c "$cpu" "$py" -sB "$root/$study/audit.py" "$arm")
done
"$py" -sB "$study/audit.py" compare "$audit" > "$audit/summary.json"
```

The comparison requires identical trial traces on the new host. The
exact number of evaluations can vary between hosts.
