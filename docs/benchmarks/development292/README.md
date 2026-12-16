# H.E.S.S. Crab sensitivity searches

**The whole tutorial ran 2.499× faster** with the revised sensitivity
scope. The paired 95% interval was 2.423–2.522×. Median elapsed time
fell from 129.626 s to 51.509 s. The stock repeat interval was
0.994–1.014×. All six slots passed the same-host output checks.
The two flux estimates together improved 2.867×. Other statements
and scope edges measured 0.975×, inside the 5% decision margin.
Even eliminating both flux estimates would leave a median 10.170 s
of stock work. Reaching 100× would require about 1.30 s for the
complete analysis at this stock median.

[Measured results](REPORT.md) · [Interactive comparison](results.html) ·
[Protocol and source data](METHOD.md) · [Parity and limitations](PROOF.md)

The [first implementation](first/asimov.rs.txt) copied the packed inputs
into Rust vectors. The [first comparison](FIRST.md) measured **2.492×**
over stock for the full tutorial. In the separate NumPy comparison,
its two larger batches were slower in the observed samples, and all
three repeat controls were unstable. The [revised kernel](../../../rust/src/asimov.rs)
borrows the aligned inputs and writes both output planes in one pass.
The protocol and source tutorial are the same across releases. The
two sets of hosts and run times differ. Each release has its own stock
controls. See the [scaling protocol](SCALING.md).

**The isolated arithmetic has a size limit in practice.** Against a
vectorized NumPy calculation with prepacked arrays, the revised kernel
measured 3.169× at 1,024 bins. The 16,384-bin result was inconclusive.
At 1,048,576 bins the ratio was 0.734× [0.688, 0.809], or about 1.99 ms
for Rust and 1.37 ms for NumPy. All three public repeat controls were
stable. This comparison omits the temporary maps that dominate the
original sensitivity calculation. For an application that already has
large packed arrays, the NumPy implementation in [scaling.py](scaling.py)
was faster at the largest tested size.

## What matched

Both implementations completed all 107 statements in each of six
matched slots. Including warm-ups, two controls and the candidate gives
36 processes per implementation. Within each slot the 19 scientific
checkpoints and their recorded aliases, joint and stacked fit results,
standard streams, warnings, eight PNGs and five normalized file products
agreed. FITS and YAML timestamps and dependent checksums can change.
The raw files are not byte-identical. The [verifier](verify.py)
rechecks recorded hashes and rejects 84 deliberately corrupted records.
It cannot reconstruct omitted state from hashes.

The original stock results themselves varied. The first differing
checkpoint between the two public stock groups is 29, the energy axes,
before the sensitivity calculation. Comparing [slot 0](slot0.json) and
[slot 1](slot1.json), 17 of 19 checkpoint digests, five of eight plot
digests, all four normalized FITS digests, stdout and the warning lists
differ. The stock joint fit statistics were 86.11856659143022 and
86.11856659141884. The scope matched the corresponding host in each
case. The cause of the cross-host variation is unresolved.

Each candidate used 82 reference trials and 4,521 or 4,527 Rust trials.
The [initial](https://github.com/BowangLan/rastropy/actions/runs/49921572873)
and [revised](https://github.com/BowangLan/rastropy/actions/runs/49923569988)
untimed audits ran on three public workers each. All six observed the
4,609-trial sequence and matched their stock reference for every recorded
trial and search exit. The two local audits observed 4,600 trials and
agreed within and across implementations. The 4,603-trial timing group
has the tutorial checks only. No separate per-trial audit covered that
sequence. See [the exact comparison boundary](PROOF.md).

The experiment uses the [original spectral analysis tutorial](https://github.com/gammapy/gammapy/blob/238150f754406a0520136f44637078d9aef6c405/examples/tutorials/analysis-1d/spectral_analysis.py)
and the [H.E.S.S. test release](https://arxiv.org/abs/1810.04516).
It reads four observations, creates and reloads ON/OFF spectra, fits
joint and stacked models, estimates fluxes in two sets of energy bins
and produces eight figures. The model, solver, cuts and sky regions
are unchanged. The study uses one of the ten projects in the
[working mix](../../workflow-mix.md). Its sample size gives no estimate
of the percentage of astronomers who use this technique.

## Where the work goes

For each flux point, Gammapy asks which source normalization would
reach a target significance. Many evaluations reuse the same instrument
response. The new scope keeps the original parameter search, computes
the predicted signal and expected counts in Rust and calls Gammapy's
own WStat on each observation. It avoids repeatedly constructing maps
and temporary datasets during eligible trials. The
[previous study](../development255/REPORT.md) evaluated frame copying
on a different host. The current comparison uses the stock tutorial
with both scopes off as its reference.

## Using the scope

Use the optional [consumer profile](consumer/pyproject.toml)
or an environment with its scientific versions. Run an existing
analysis using the [script launcher](../../scripts.md#gammapy-spectrum-sensitivity)
or wrap the existing call directly.

```python
import rastropy as r

with r.capture_dispatch() as calls, r.accelerate_gammapy_sensitivity():
    flux_points = fpe.run(datasets=datasets)
print(calls)
```

Use a synchronous search with exclusive access to the model and datasets.
Both the script and Python interfaces temporarily replace two Gammapy
methods. This scope is specific to Gammapy 2.2. Its performance depends
on the number of eligible ON/OFF searches.

## Checking the evidence

From a clean clone, run the commands below on Linux x86-64.
The [verifier](verify.py) checks the committed records and tests
corruption handling without importing Gammapy. The standalone
[solver](prove.py) checks 13 properties of a small mathematical model.

```sh
study=docs/benchmarks/development292
uv sync --locked --python 3.12.16 --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
uv run --locked --no-sync python -B "$study/verify.py"
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/analysis.py" --first | cmp - "$study/FIRST.md"
node "$study/check_chart.mjs"
PYTHONPATH="$PWD" uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
```

The separate trial replay downloads the hash-checked public inputs and
runs the full script twice in fresh directories. Its observer records
each normalization before the statistic, the scalar statistic and
the state after null restoration. It checks them in sequence, then
compares the estimator result and state on exit. It saves three
ordered digest columns per search in [qualification.json](qualification.json)
and leaves the individual trial digests in the output directory.
Use the same shell to run these additional checks.

```sh
profile="$study/consumer"
uv sync --project "$profile" --locked --python 3.12.16
export PYTHONPATH="$PWD/src:$PWD" PYTHONHASHSEED=0 MPLBACKEND=Agg TZ=UTC
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
export SOURCE_DATE_EPOCH=1483228800
out=$(mktemp -d)
export GAMMAPY_DATA="$out/inputs" MPLCONFIGDIR="$out/mpl"
uv run --project "$profile" --locked --no-sync python -B -m pytest -q tests/test_gammapy_sensitivity.py
uv run --project "$profile" --locked --no-sync python -B "$study/upstream.py"
uv run --project "$profile" --locked --no-sync python -B "$study/qualify.py" "$out"
```

The [upstream check](upstream.py) exercises five tests distributed in
the pinned Gammapy wheel, including a negative-excess measurement.
These are fallback tests. The [synthetic cases](../../../tests/test_gammapy_sensitivity.py)
compare the accelerated and stock paths on fully constructed Gammapy
objects. They also check packed calculations at 1, 1,024, 16,384 and
1,048,576 bins. The large arrays are numerical stress tests and do
not count as additional timed observations.

The [digest manifest](digests.json) covers both releases. The current
measurements use [faf0fbb](https://github.com/BowangLan/rastropy/commit/faf0fbbb1fb3a4ceb55d6fd20f3c041a046992d9).
The first measurements use [58446a6](https://github.com/BowangLan/rastropy/commit/58446a60206f8f04ab58ac4532242442a4af3288),
with independent audits at [91be2cb](https://github.com/BowangLan/rastropy/commit/91be2cb3ff3e70364410e297adab66a27e662f66).
The first audit driver assumed 4,600 trials after the local dry run.
Public timings showed that the root solver can take a different number
of steps on another host. The published audit checks all stock and
candidate trials in order and requires the dispatch total to equal
that stock count. The timing design and acceptance criteria were
unchanged.
