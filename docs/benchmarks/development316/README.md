# Fitting and evaluating spectra

The full [Specutils quickstart](https://docs.astropy.org/projects/specutils/en/stable/)
ran **1.16× as fast** with Rastropy. The original tutorial took 163.49 ms.
With the existing Jacobian optimization it took 140.60 ms. Enabling
polynomial evaluation too gave 140.98 ms. The extra option had no clear
effect on the whole guide, which reads 3,827 samples, renders two plots
and measures the H-alpha equivalent width.

[Full timing table](REPORT.md) · [Reproduction protocol](METHOD.md) ·
[Parity and assumptions](PROOF.md) · [Ten projects](../../workflow-timings.md)

## What changes in the code?

The SDSS guide calls `fit_generic_continuum`. Its default nonlinear
fitter used five Rust Jacobians and evaluated the polynomial 32 times
in Rust on the validation pass.

```python
import rastropy
from specutils.fitting import fit_generic_continuum

reference = fit_generic_continuum(spectrum)
with rastropy.accelerate_polynomial_fits(models=True):
    accelerated = fit_generic_continuum(spectrum)
```

The solar study fits a cubic trend with `LinearLSQFitter`, then subtracts
it from the measured flux. Both sides use Astropy's original linear
solver. Rust constructs its basis matrix and evaluates the fitted model.
See the [runnable example](../../polynomial-fits.md#evaluating-a-model-and-fitting-a-linear-trend).

## Complete fits

The first row is the SDSS guide. The other rows use three overlapping
cuts of the [IAG solar flux atlas](https://www.astro.physik.uni-goettingen.de/research/flux_atlas/).
Each bar includes the fit and residual for the solar rows. Compare
within a row. A shorter bar means less time. An em dash indicates that
the two unmodified runs disagreed too much to judge the speedup.

<picture>
  <source media="(max-width: 640px)" srcset="fits-mobile.svg">
  <img src="fits.svg" alt="SDSS guide 1.16×. Solar fit and subtraction at 32,768 samples unstable, 262,144 samples 1.12×, 4,057,462 samples unstable.">
</picture>

The SDSS result comes from 32 paired rounds with a stable stock
repeat. It supersedes the [earlier 21-round comparison](../development268/README.md)
in the project chart. The inputs, optimizer, two plots and 24 selected
statements are unchanged. The solar fits add no project votes.

## Evaluating the fitted model

For an existing model on 4,057,462 observed wavenumbers, evaluating
the cubic took **32.92 ms with Astropy and 13.78 ms with Rastropy**.
The gain on that step does not apply to the least-squares solve.
The complete linear fit includes this operation.

<picture>
  <source media="(max-width: 640px)" srcset="values-mobile.svg">
  <img src="values.svg" alt="Cubic evaluation on 32,768 samples 1.47×, 262,144 samples 1.41× and 4,057,462 samples 2.40×.">
</picture>

<details>
<summary>How long did it take to build the basis matrix?</summary>

The first measurement gave no reliable decision at any size. Even
the apparent gain on the full atlas failed the stock-repeat check.

<picture>
  <source media="(max-width: 640px)" srcset="basis-mobile.svg">
  <img src="basis.svg" alt="Basis matrix results for 32,768 samples unstable, 262,144 samples unstable and 4,057,462 samples unstable.">
</picture>

</details>

## Does the result depend on which process ran each version?

In the [first experiment](REPORT.md), each mode had a dedicated
interpreter. On the full atlas, two copies of stock Astropy took
373.17 and 352.10 ms for the fit. The [follow-up](SHARED.md)
kept the data, solver and compiled implementation the same and
alternated all four modes in **one interpreter**. Each mode saw
the same input allocations. Both stock modes had Rastropy imported
and all original Astropy methods in place.

The follow-up passed all nine repeat checks in 20 paired rounds per
size. On the full atlas the fit took 376.27 ms with stock and 340.42 ms
with the extended scope. Evaluating a prepared model ran 2.44× as fast,
while the complete fit and subtraction ran 1.09× as fast. At 32,768
samples neither the fit nor the basis construction cleared the 5%
threshold. See the [paired intervals](shared/REPORT.md). Different
hosts and possible carryover between modes limit comparisons across
experiments. The two experiments are reported separately.

<picture>
  <source media="(max-width: 640px)" srcset="shared-mobile.svg">
  <img src="shared.svg" alt="One interpreter, in order of fit, evaluation and basis. At 32,768 samples 1.02×, 1.46×, 1.02×. At 262,144 samples 1.20×, 1.73×, 1.09×. At 4,057,462 samples 1.09×, 2.44×, 1.56×.">
</picture>

## Why can two stock fits give different coefficients?

On the 262,144-sample cut the two jobs gave different fitted coefficients
even with unmodified Astropy. In a [stock-only experiment](PROOF.md#stock-solver-variation),
changing the OpenBLAS implementation used by NumPy reproduced the
two sets of results. Their fitted fluxes differed by at most
4.44 × 10⁻¹⁶. The same-host comparisons still required identical bytes.

## Reproduce the results

From a full checkout on Linux x86-64 with uv and Rust, verify both
campaigns and the measured source versions. Omit `--git` in a
shallow clone. The large boundary checks allocate several hundred MiB.

```sh
study=docs/benchmarks/development316
uv sync --locked --python 3.12.16
export PYTHONPATH="$PWD/src:$PWD"
uv run --locked --no-sync python -B "$study/verify.py" --git
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/followup.py" --git
uv run --locked --no-sync python -B "$study/libraries.py"
uv run --locked --no-sync python -B "$study/followup.py" --report | cmp - "$study/shared/REPORT.md"
uv run --locked --no-sync python -B "$study/charts.py" --check
uv run --locked --no-sync python -B "$study/audit.py" --large | cmp - "$study/limits.json"
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked --no-sync python -B -m pytest -q tests/test_polynomial*.py tests/test_native_buffers.py
```

The [installed test replay](upstream.py) also needs the pinned
Specutils environment and Python 3.12. The second process checks
the [archived results](upstream.json) and compares derivative calls
against the first process on the same host.

```sh
consumer=docs/benchmarks/development268/consumer
uv sync --locked --project "$consumer" --python "$PWD/.venv/bin/python"
export PYTHONPATH="$PWD/src:$PWD" PYTHONHASHSEED=0 MPLBACKEND=Agg
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
out=$(mktemp -d)
for arm in stock current; do
    uv run --locked --no-sync --project "$consumer" --with pytest==9.2.0 \
        python -B docs/benchmarks/development316/upstream.py "$arm" "$out"
done
```

For new timings, use a clean checkout and an empty directory per job.
The [driver](measure.sh) downloads the pinned inputs and builds a fresh
release wheel. It temporarily syncs the main environment without the
project. Restore it after the jobs. The [shared launcher](../../../.github/workflows/continuum-shared.yml)
uses the same setup and selects the other entry script.

```sh
study=docs/benchmarks/development316
out=$(mktemp -d)
echo "Saving measurements under $out"
for size in guide medium large super; do
    bash "$study/measure.sh" "$size" "$out/isolated-$size"
done
sed 's|"$study/run.py"|"$study/shared.py"|' "$study/measure.sh" > "$out/shared.sh"
for size in medium large super; do
    bash "$out/shared.sh" "$size" "$out/shared-$size"
done
uv sync --locked
uv run --locked --no-sync python -B "$study/libraries.py" --atlas "$out/isolated-large/solar"
```
