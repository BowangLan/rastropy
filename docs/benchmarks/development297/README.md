# Independent cosmology proposals in emcee

The complete three-lens notebook ran **50.17× faster on one CPU**
(95% interval 48.61–51.81×) and **94.84× faster with four CPUs**
(89.97–96.57×). Neither met the 100× threshold. Only the complete
single-CPU comparison counts towards the [ten-project assessment](../../workflow-mix.md).
The parallel sampling cell alone reached 102.04× at the median,
with a lower endpoint of 96.84×. That clock excludes simulation
and plotting.

The same runner took 134.09 s for stock, 135.53 s for the second stock
control, 7.68 s for six earlier scopes, 2.71 s with the ensemble scope
on one CPU and 1.44 s with that scope on four CPUs. Values are medians
over ten rounds. Reported speedups pair visits within each round.
Stock/control was 1.001× [0.953, 1.020]. One ensemble worker was
2.827× [2.774, 2.903] faster than the six scopes. Using four CPUs
reduced wall time but raised median process CPU from 2.71 to 4.51 s.

The five audits matched 17,939 grids, 53,817 lens terms and all 200
completed ensemble moves. Both new modes dispatched all 401 calls
in the audit. Each of the 55 notebook visits matched the saved
stock observations, including the 10,000 retained parameter pairs,
log probabilities, posterior percentiles, plot pixels, simulated
data and final global random state.

* [Paired estimates, wall time, CPU, memory and numerical errors](REPORT.md)
* [Interactive comparison](results.html) to download and open locally
* [Fixed protocol and original data](METHOD.md)
* [Input domain, proof obligations and parity gaps](PROOF.md)
* [Installation and use on an existing script](../../lens-ensembles.md)

## Reading the results

Compare configurations within a row. Hosts, sample counts and
redshifts differ between rows. The three controlled file scans
measured the following paired speedups, including scope setup and
parsing. Each uses 32 cosmologies. The last column uses four CPUs.

| Lens | Rows | Stock / serial | Six scopes / serial | Stock / parallel |
|---|---:|---:|---:|---:|
| J1206 | 67,570 | 6.266× | 1.367× | 6.853× |
| RXJ1131 | 500,000 | 3.558× | 1.237× | 4.395× |
| PG 1115 | 3,626,960 | 2.237× | 1.169× | 3.370× |

For example, on PG 1115 the per-round 100× budget had a median of
36.5 ms. Setup and file parsing alone took 543.5 ms on the median
single-worker visit. Across all 30 file rounds, even a free inner
evaluation would have left the total above its target. The
[example](../../../examples/lens_ensemble.py) uses the original
NumPy text parser. The scope works inside the sampler.

Each density used the grid ceiling chosen by hierArc for that system.
An [independent calculation](science.py) parsed the tokens, integrated
the background expansion from zero to the relevant knots, inverted a
two-dimensional covariance explicitly and accumulated the unweighted
density in extended precision. Its largest absolute difference from
the 96 recorded stock log likelihoods was 4.34 × 10⁻¹³ or less.
SciPy integration and the chosen interpolation model are shared
assumptions. These errors are diagnostics for the algorithm at
the tested points, without a bound on physical modelling error.

## The effect of CPU dispatch

The hosted stock result matches the [earlier four-scope study's
stock notebook](../development281/lens.json). Comparing against the
[previous six-scope study's stock run](../development295/notebook.json)
on a different runner found one differing field. Of 10,000 retained
log probabilities, 3,393 differed by at most two representable steps
(1.42 × 10⁻¹⁴). Every other recorded output matched. The archive
verifier checks both digests against the [actual vectors](../development281/replays.json)
and reconstructs the differences. An [earlier experiment](../development281/BLAS.md)
reproduced both digests on one machine by changing the selection of
OpenBLAS routines. The hosted workers did not record their chosen
BLAS kernels, so we cannot attribute the difference uniquely.

In a separate unscored experiment, [profiles.py](profiles.py) ran
the same 32 J1206 proposals in 24 fresh processes on one machine.
The first two digits of each label select the OpenBLAS implementation
for NumPy and SciPy independently (0 for Haswell, 1 for Sandybridge).
The third selects whether to disable NumPy's X86_V3 dispatch. The
experiment disabled the higher dispatch levels for both groups and
recorded the cores reported by both loaded libraries.

All eight configurations agreed **within** each configuration on
stock, one worker and three workers. Their grids, lens terms, RNG
and outputs matched. Across configurations, changing NumPy BLAS
altered nine of 32 stock scores in each of four matched comparisons.
The maximum difference was three representable steps, about
5.33 × 10⁻¹⁵. Changing just SciPy BLAS or just NumPy dispatch altered
zero scores in this experiment. The four Haswell NumPy results also
matched the hosted J1206 stock trace and output. CPU-dependent stock
rounding limits portable claims of bit identity. The
[replay records](profiles.json) contain instrumentation and are
excluded from every speed comparison.

## Inspect the archive

The [hosted jobs](https://github.com/BowangLan/rastropy/actions/runs/49990265069)
measured [this commit](https://github.com/BowangLan/rastropy/commit/f0067405a0f7fbc92a796552782e89fca384c42c).
The original records for the [notebook](notebook.json),
[J1206](medium.json), [RXJ1131](large.json) and [PG 1115](super.json)
include the CPU sets, release identities, ordered visits, clocks and
audit results. The [checksums](pins.json) include those files, the
CPU experiment and the [independent calculations](science.json).

In a current checkout with uv, Node and a Rust toolchain, verify
the archived records offline after installing dependencies.

```bash
set -euo pipefail
export PYTHONPATH="$PWD"
study=docs/benchmarks/development297
uv sync --locked --python 3.12.16
uv run --locked --no-sync python -B "$study/verify.py"
uv run --locked --no-sync python -B "$study/report.py" | cmp - "$study/REPORT.md"
node "$study/check_chart.mjs"
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
```

The verifier recomputes the balanced order, expects a single binary
per task, checks source and input hashes, validates CPU affinity and
reconstructs the estimates. It also rejects 80 deliberately modified
records. It checks precomputed digests of observed arrays and event
streams. Regenerate the original arrays and traces by rerunning the
workload. The stored hashes alone cannot recover their contents.

## Rerun with fresh processes

Use a clean Linux x86-64 checkout with at least two logical CPUs,
Bash, curl, unzip, taskset, uv and Rust. The commands below launch
220 processes in total. Allow several hours for the notebook.
For a shorter run select one of the three data sizes in the loop.
Save the output directory. Reusing completed runs as new observations
is disallowed by the driver.

```bash
set -euo pipefail
study=docs/benchmarks/development297
out=$(mktemp -d)
for task in medium large super notebook
do
    bash "$study/measure.sh" "$task" "$out/$task"
done
PYTHONPATH="$PWD" .venv/bin/python -B "$study/report.py" --fresh "$out" > "$out/report.md"
```

To recompute the independent check, use the three downloaded
files and a platform with at least 63 explicit significand bits in
`np.longdouble`. Compare the resulting scores within the limits
in [verify.py](verify.py). Rounding can vary by platform.

```bash
mkdir "$out/data"
for task in medium large super
do
    read -r url name hash < <(PYTHONPATH="$PWD" .venv/bin/python -B "$study/study.py" "$task")
    ln -s "$out/$task/$name" "$out/data/$name"
done
py=docs/benchmarks/development275/consumer/.venv/bin/python
PYTHONPATH="$PWD" "$py" -Bs "$study/science.py" "$out/data" > "$out/check.json"
```

For the unscored CPU comparison, follow the [release build instructions](../../lens-ensembles.md#try-a-public-distance-chain)
to install the editable extension and the consumer profile. Use a
host supporting X86_V3 and both OpenBLAS cores. Run the next command
in the same shell as the previous block.

```bash
export PYTHONPATH="$PWD/src:$PWD" OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
"$py" -Bs "$study/profiles.py" "$out/data" > "$out/cpu.json"
"$py" -Bs -m pytest -q tests/test_lens_ensembles.py
```
