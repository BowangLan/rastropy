# Fitting the Crab spectrum

The [Gammapy 2.2 tutorial](https://github.com/gammapy/gammapy/blob/238150f754406a0520136f44637078d9aef6c405/examples/tutorials/analysis-1d/spectral_analysis.py)
uses four H.E.S.S. observations. All 107 statements took a median
**91.30 seconds with Gammapy and Astropy**, **12.65 seconds with the
prior Rastropy scopes** and **11.06 seconds with flux point reuse**.
The paired speedup was **8.23× over stock** (95% interval 8.03–8.63×)
and **1.12× over prior** (1.12–1.14×).

<picture>
  <source media="(max-width: 640px)" srcset="tutorial-mobile.svg">
  <img src="tutorial.svg" alt="Speed relative to stock Gammapy. The full tutorial ran 8.23× as fast, both figures 2.81×, the 27-bin figure 2.86× and the 14-bin figure 2.77×.">
</picture>

Read each set of bars independently. Shorter is faster. The speedups
are medians of eight within-host ratios. Dividing two medians can give
a different value. [Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development332/compare.html)
and open it locally to switch between stock and prior.
[See all elapsed and CPU times, peak memory and controls](REPORT.md).

## Which calculation changed?

Each figure fits a spectrum three times, once for each definition of
the fit statistic, and draws the results including uncertainty bands.
The second figure combines energy bins to remove upper limits. Both
figures are included in the full tutorial.

| Operation | Gammapy 2.2 with Astropy | With flux point reuse |
|---|---|---|
| `Fit.run([dataset])` | Builds a temporary sky model for each prediction | Evaluates the changing spectrum on the prepared energy grid |
| `chi2` | Recomputes reference flux and error arrays | Reuses those arrays and squares the residuals in Rust |
| `distrib` | Selects asymmetric errors and handles upper limits | Rust picks the error on either side. SciPy still evaluates upper limits |
| `profile` | Calls one SciPy interpolator per bin per trial | Rust evaluates the same quadratic curves from SciPy knots and coefficients |
| Reduction and fit | Applies masks, sums and fits with Minuit | Same Gammapy code |

The [prior setup](../development322/README.md) already batches
sensitivity searches, shares model covariance and accelerates WStat.
To get the new behavior on a single eligible dataset, keep the fit call
and pass `flux_points=True`. The model changes in place during fitting.

```python
from gammapy.modeling import Fit
import rastropy

with rastropy.accelerate_gammapy_fits(flux_points=True):
    result = Fit().run([flux_points_dataset])
```

[Run a small example with uv](../../scripts.md#fitting-a-flux-point-spectrum).
In each timed tutorial, six evaluations used Gammapy and 364 used Rust.
The independent [trial check](audit.json) matched 7,754 per-bin values
byte for byte. This is empirical evidence within the [documented domain](PROOF.md).

## Reproduce the comparison

Use the [measurement procedure](METHOD.md) for eight new timing runs.
For the saved results, run these checks at the repository root.
The Git check needs history through the [measured revision](https://github.com/BowangLan/rastropy/commit/75f922386575ca3e62ef58d6c55b017632c772a9).

```sh
export PYTHONPATH="$PWD/src:$PWD"
study=docs/benchmarks/development332
uv run --locked python -B "$study/verify.py" --git
uv run --locked python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked python -B "$study/charts.py" --check
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
```

For the separate trial check, first prepare the release extension and
[locked consumer](../../scripts.md#fitting-a-flux-point-spectrum). Set
`GAMMAPY_DATA` to the absolute directory containing the [seven inputs](../development292/inputs.json).
Use an available CPU from your affinity mask.

```sh
root="$PWD"
out=$(mktemp -d)
study="$root/docs/benchmarks/development332"
python_fit="$root/docs/benchmarks/development292/consumer/.venv/bin/python"
cpu=$("$python_fit" -c 'import os; print(min(os.sched_getaffinity(0)))')
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg MPLCONFIGDIR="$out/mpl"
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1 SOURCE_DATE_EPOCH=1483228800
for role in stock current; do
    mkdir "$out/$role"
    (cd "$out/$role" && PYTHONPATH="$root" taskset -c "$cpu" "$python_fit" -sB "$study/audit.py" "$role")
done
"$python_fit" -sB "$study/audit.py" compare "$out"
```

The last command compares the entire trial records on that host and
prints a summary. Hardware, binary, source revision and output hashes
can differ from those archived here.
