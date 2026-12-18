# How much time does a shared spectrum save?

[Run a small example](../../scripts.md#joint-spectrum-fits) ·
[Download the offline comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development333/compare.html) ·
[Inspect all timings](REPORT.md) · [Parity contract](PROOF.md)

## Fitting four H.E.S.S. observations of the Crab Nebula

Gammapy with Astropy took **109.53 seconds** for the full analysis.
Rastropy took **12.30 seconds**. The 107 original statements include
the joint fit, which took **2.365 seconds** and **0.392 seconds**
respectively. Compare bar lengths within a row. Shorter is faster.

<picture>
  <source media="(max-width: 640px)" srcset="tutorial-mobile.svg">
  <img src="tutorial.svg" alt="Gammapy, previous Rastropy and Rastropy with joint fitting. The full tutorial ran 8.98× as fast as stock and its joint fit ran 6.36× as fast.">
</picture>

**Prior** uses batched sensitivity trials, shared covariance, WStat
and [flux point fits](../development332/README.md). **Rastropy** changes
one option in that configuration. Adding `joint=True` took the fit
from 1.446 s to 0.392 s, a further **3.67×**. The full tutorial improved
by **1.10×** over Prior. Each bar shows the median time on eight hosts.
Each speedup is the median of the eight within-host ratios. Dividing
the bar labels can give a different answer.

For a given trial, Gammapy integrates the same model over the same
energy bins for four observations. [Rastropy](../../../src/rastropy/_gammapy_joint.py)
shares that integral. Each observation keeps its own exposure, response,
mask and background. [Rust](../../../rust/src/wstat.rs) evaluates WStat.
Gammapy still chooses the next trial through Minuit.

```python
from gammapy.modeling import Fit
import rastropy

# Give each call a fresh, equivalent copy because the fit changes the model.
original = Fit().run(make_datasets())
with (
    rastropy.accelerate_gammapy_covariance(shared_model=True),
    rastropy.accelerate_gammapy_fits(joint=True),
):
    accelerated = Fit().run(make_datasets())
```

These are the two scopes needed for the joint fit. The [complete
tutorial](METHOD.md) also enables `flux_points=True` on the fit scope
and `accelerate_gammapy_sensitivity(batch=True)`.

## Scanning 13 candidate spectral indices

The same scopes work with `Fit().stat_profile(datasets, index)` for a
fixed scan without refitting the other parameters. Each bar covers the
full scan, including scope entry, exit and parameter restoration.

<picture>
  <source media="(max-width: 640px)" srcset="scans-mobile.svg">
  <img src="scans.svg" alt="The four real spectra ran 4.37× as fast as stock. Repeating those inputs to make 32 spectra gave 3.15×. At 256 spectra the stock repeat was too noisy to claim a speedup.">
</picture>

Only four observations are independent. The two [larger scans](SCALING.md)
repeat the real responses to simulate more work. **Noisy repeat** means
the two stock runs disagreed beyond the preset tolerance. For 256
spectra the interval for stock divided by repeat was 0.855–1.022.
We show both measured times and withhold a speedup for that row.

## What matched?

Each of the 64 tutorial visits matched the first stock run on its
host across 19 checkpoints, eight plots, warnings, captured streams
and five normalized products. A separate [trial audit](audit.json)
matched all 244 Minuit proposals and 976 observation records, including
prediction caches and held covariance references. The first four
likelihood calls used Gammapy. Rust handled the next 976, including
the final evaluation. There were 210 spectral integrations and
630 reuses. These are observed results. The [solver checks](PROOF.md)
cover specific indexing, sharing and state properties. Full equivalence
of the floating-point computations remains open.

## Reproduce the comparison

Use the [measurement procedure](METHOD.md) for eight new timing runs.
For the saved results, run these checks at the repository root.
The Git check needs history through the [scan revision](https://github.com/BowangLan/rastropy/commit/4057a6fa6af01f1781fef15975ba1574baff3e4b).

```sh
export PYTHONPATH="$PWD/src:$PWD"
study=docs/benchmarks/development333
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
study="$root/docs/benchmarks/development333"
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
