# How long does one very long light curve take?

Compare Astropy, a direct Rastropy import and the unchanged Astropy
call inside a Rastropy scope. These fits use one complete light curve
at a time. The [two-million-curve search](../sparse_dispatch/README.md)
addresses a different question about throughput on short records.

[Timing plan](METHOD.md) · [Unmodified reference](../gaussian_pruning/million.py)
· [100,000 samples](../gaussian_pruning/pilot.json) · [1,000,000 samples](../gaussian_pruning/million.json)

```python
from astropy.stats import bayesian_blocks
from rastropy.stats import bayesian_blocks as fast_blocks
import rastropy

# Each line fits the same times, measurements and uncertainties.
stock = bayesian_blocks(t, x, sigma, fitness="measures", p0=0.05)
direct = fast_blocks(t, x, sigma, fitness="measures", p0=0.05)
with rastropy.accelerate_bayesian_blocks():
    scoped = bayesian_blocks(t, x, sigma, fitness="measures", p0=0.05)
```

## Reproduce the experiment

To verify just the two output records in a supported checkout,
[replay the accelerated calls](../gaussian_pruning/README.md#does-the-same-solver-work-on-one-million-observations).
The full comparison takes hours. The workflow below uses the public
Linux x86-64 release and standard CPython 3.12.16. Run it in a checkout
of the benchmark sources. Use a CPU in the current affinity mask.

```sh
out=$(mktemp -d)
base=https://github.com/BowangLan/rastropy/releases/download/preview-20261221-b6811fd
wheel=rastropy-0.13.0-cp312-cp312-manylinux_2_28_x86_64.whl
uv venv --python 3.12.16 "$out/env"
py="$out/env/bin/python"
uv pip install --python "$py" --only-binary :all: -r "$base/timeseries.txt"
curl -fsSL "$base/$wheel" -o "$out/$wheel"
cpu=$("$py" -c 'import os;print(min(os.sched_getaffinity(0)))')
script=docs/benchmarks/long_curve/measure.sh
bash "$script" "$out/$wheel" "$py" "$cpu" "$out/small.jsonl" --practice
```

The practice job uses 2,000 points to check all three paths. It supplies
no comparison data. For the full run, keep the same shell environment
and choose a new output file.

```sh
bash "$script" "$out/$wheel" "$py" "$cpu" "$out/all.jsonl"
```

The [driver](run.py) preserves each result and its timestamps in
execution order. The [worker](worker.py) checks release files, native
dispatch and restoration. An incomplete run lacks the final digest
and cannot supply a published speedup. The complete plan calls for
six rounds of the 100,000-point curve and three of the million-point
curve. The earlier development timings are excluded.

The [offline verifier](verify.py) checks the original nine input
files, host, installed build, exact observations and visit order.
It can check a prefix of the measured journal. The [analysis](analysis.py)
requires a final record with all 27 visits. [Boundary tests](../../../tests/test_long_curve_costs.py)
exercise incomplete records and both sides of the 5% rule using
integer nanoseconds. Run these tests without repeating a long fit.

```sh
uv run --locked --no-sync python -m pytest -q tests/test_long_curve_costs.py
```
