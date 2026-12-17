# Reusing distances in hierArc

With six optional scopes the complete [three-lens notebook](METHOD.md)
took a median **17.85 seconds**, compared with **266.97 seconds** for
stock and **24.10 seconds** with the previous five scopes on the
same CPU. Paired by round, that is **14.912×** over stock (95%
bootstrap interval 14.806–15.146×) and **1.355×** over five scopes
(1.339–1.371×). The stock control interval was 0.996–1.008×.
A 100× run would have about 2.49 s left for sampling if the measured
simulation and plotting times stayed fixed. Sampling took 17.67 s.

All 36 notebook processes reproduced the observed stock data and
outputs including the posterior chain, log probabilities, percentiles,
last random state and plot. The four audit processes also agreed on all
17,939 cosmology grids, 53,817 prediction triples and 53,817 density
queries and results. The [unscored replica](replica.json) ran stock
and six scopes again on a second host. Both also matched the published
stock results and traces. The second host used the baseline NumPy
logarithm. The timed job recorded its CPU model but did not sample
NumPy dispatch. Cross-profile identity remains unproven.

The [H0LiCOW scans](METHOD.md) used all 67,570, 500,000 and 3,626,960
samples respectively. The six scopes together gave **4.78×, 2.80×
and 1.93×** over stock. The additional scope alone had no conclusive
effect on any full scan. Parsing and entering scopes already exceeded
the total 100× budget in every round. The clock after parsing showed
a 1.066× gain for J1206 over five scopes. The scans and nested clocks
receive no additional votes in the [ten-project mix](../../workflow-mix.md).

See the [full timing tables](REPORT.md), [interactive comparisons](results.html),
[predeclared protocol](METHOD.md), [parity limits and CPU experiment](PROOF.md)
and [original jobs](https://github.com/BowangLan/rastropy/actions/runs/49958213737).
Raw records for the [notebook](notebook.json), [J1206](medium.json),
[RXJ1131](large.json) and [PG 1115](super.json) include one unscored audit and
eight balanced timing rounds. Scope entry and exit count toward the
complete operation. Times exclude installation, process startup and
downloads. The [data example](../../../examples/lens_predictions.py)
tests software behavior. It cannot establish a value for the Hubble constant.

## Try the integration

Keep the original imports. The [context manager](../../cosmology.md#lens-predictions-during-sampling)
only wraps the public hierArc prediction method. The command below
opts into all six scopes in the tested environment. Run from the
repository root with Rust, uv, Linux x86-64 and a fresh output path.

```bash
set -euo pipefail
study=docs/benchmarks/development295
consumer=docs/benchmarks/development275/consumer
uv sync --locked --python 3.12.16 --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
uv sync --locked --project "$consumer" --python "$PWD/.venv/bin/python"
export PYTHONPATH="$PWD/src:$PWD"
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
export MPLBACKEND=Agg PYTHONHASHSEED=0 TZ=UTC SOURCE_DATE_EPOCH=1483228800
py="$consumer/.venv/bin/python"
out=$(mktemp -d)
read -r url name hash < <("$py" -B "$study/study.py" medium)
curl --proto '=https' -fsSL "$url" -o "$out/$name"
echo "$hash  $out/$name" | sha256sum --check
"$py" -Bs examples/lens_predictions.py J1206 "$out/$name" "$out/original.npy"
"$py" -Bs -m rastropy --scope flat-models --scope hubble-scales \
    --scope lensing --scope lensing-distances --scope lensing-kde \
    --scope lens-predictions --audit examples/lens_predictions.py \
    J1206 "$out/$name" "$out/scoped.npy"
cmp "$out/original.npy" "$out/scoped.npy"
```

## Check the evidence

Continue in the same shell. The verifier reads the [hash list](pins.json),
recomputes the pairing and dispatch checks, validates the scientific
outputs and challenges the checker with 64 altered observations.
It also reconstructs the data behind all 24 comparisons in the chart.

```bash
uv run --locked --no-sync python -B "$study/verify.py"
uv run --locked --no-sync python -B "$study/report.py" | cmp - "$study/REPORT.md"
node "$study/check_chart.mjs"
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
"$py" -Bs -m pytest -q tests/test_lens_predictions.py tests/test_lensing_distances.py
"$py" -Bs "$study/check_upstream.py" "$out/data"
"$py" -Bs "$study/compare_profiles.py" "$out/profiles"
```

The upstream check downloads six verified files to reconstruct two
missing test fixtures in a temporary copy. Use `--installed-only` to
check the original installation offline. The CPU diagnostic always
repeats default dispatch and limits it only on compatible hardware.

## Collect fresh measurements

Use a clean checkout and a new directory. `measure.sh` installs its
own wheel and synchronizes the project environment without the editable
package. The historical jobs used revision `b3aadca303b638c17ba8c1d6ed16c0055cea5c19`.
Rerunning on a newer revision measures that revision. Keep the versions
and hashes alongside every comparison.

```bash
runs=$(mktemp -d)
for task in medium large super notebook; do
    bash "$study/measure.sh" "$task" "$runs/$task"
done
PYTHONPATH="$PWD" uv run --locked --no-sync python -B "$study/report.py" --fresh "$runs"
for task in medium large super; do
    read -r url name hash < <("$py" -B "$study/study.py" "$task")
    ln -s "$runs/$task/$name" "$runs/$name"
    ln -s "$runs/$task/measurements.json" "$runs/$task.json"
done
"$py" -Bs "$study/science.py" "$runs" > "$runs/science.json"
uv sync --locked --python 3.12.16 --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
"$py" -Bs "$study/distances.py" "$runs" > "$runs/distances.json"
cpu=$(python3 -c 'import os; print(min(os.sched_getaffinity(0)))')
taskset -c "$cpu" "$py" -Bs "$study/replicate.py" "$runs/notebook/lens.ipynb" "$runs/replay"
```

The fresh report accepts a subset of complete run directories. The
last three checks require the corresponding raw files. The independent
density calculation needs NumPy long double with at least 63 mantissa
bits. Keep stock and scoped processes on one host and leave numerical
dispatch at its default for timing.
