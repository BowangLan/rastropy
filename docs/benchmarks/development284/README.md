# CCD calibration with independent errors

[Use with Astropy](../../ccdproc-spatial.md) · [Results](REPORT.md) · [Interactive comparison](results.html) · [Method](METHOD.md) · [Proof and limits](PROOF.md)

The full [CCDProc guide](https://github.com/astropy/ccdproc/blob/f078a443076ad87ba4bf9250d525f0c9ff68c3cf/docs/reduction_toolbox.rst#L39-L339)
took **90.25 ms with stock Astropy and 24.61 ms with Rastropy**. Its
paired speed ratio was 3.67×. The previous build took 25.17 ms on the
same runner. The 2.1% incremental gain falls below the prespecified
5% threshold. This workflow contributes zero 100× votes to the
[ten-project panel](../../workflow-mix.md).

The larger effect was on the observed Palomar detector. Across 8.59 million
pixels, the stock pipeline took 25.00 s, the previous wheel took 1.00 s,
and the new wheel took 0.68 s. This includes error estimation and propagation,
cosmic-ray detection and replacement, overscan subtraction and trimming on
an in-memory exposure. It excludes FITS I/O. Each detector size used its
own runner. Comparing the two builds on each runner gives a 1.28× to 1.60×
improvement over the previous wheel. Do not divide timings from the
[earlier experiment](../development267/REPORT.md) by these timings.

For a single medium gain correction, opening both scopes each time was
**slower** than stock (2.58 ms versus 2.31 ms). Both scopes are useful
across the complete reduction. Only the uncertainty scope is relevant to
the gain call. [An additional local test](overhead.py) timed empty scopes
and repeated the operation in one warmed interpreter. The local stock
control interval crossed the 5% limit, so the isolated scope effect on
elapsed gain time remains inconclusive. We keep those data separate.

## Equality on one machine and variation between machines

The [measurement jobs](https://github.com/BowangLan/rastropy/actions/runs/49794154686)
used revision [65283cc](https://github.com/BowangLan/rastropy/commit/65283cc0daafabc32ed68ffe81e531d0a5d7d6d3).
All 1,032 calls, including warmups, matched the stock reference on their
respective runner. The guide compared 62 outputs for each invocation,
including overwritten assignments. Each accelerated invocation used one
native median and five native uncertainty calculations. Three other
propagations involved nonfinite errors and ran in Astropy. The detector
reductions matched all eight saved outputs at each scale from the earlier
experiment. Times, CPU observations, route counts, peak RSS and hashes
are in [guide](guide.json), [medium](medium.json), [large](large.json)
and [super](super.json).

Ten of the 62 guide hashes differed from the earlier **stock** run.
[Replaying stock alone](https://github.com/BowangLan/rastropy/actions/runs/49795134675)
reproduced both sets of results on the same Xeon, with the same input
and dependency binaries. The [eight combinations](reference.json) cover
three independent switches, in tag order.

| Switch from 0 to 1 | Effect on the recorded guide outputs |
|---|---|
| NumPy OpenBLAS from SkylakeX to Haswell | Seven data arrays changed starting at the fitted overscan subtraction |
| SciPy OpenBLAS from SkylakeX to Haswell | No additional changes in this experiment |
| NumPy dispatch from the available V4 and AVX512_ICL features to V3 | Three standard deviation arrays changed after flat-field correction and CCD processing |

Tag 000 matched the timing worker. Tag 111 matched the
[local stock profile](local.json). Every changed array in all eight
combinations matched one of those two observations. The largest absolute
pixel change was 4.44 × 10⁻¹⁵. Masks and recorded state agreed. These
comparisons isolate configuration effects on this input. They do not
identify the precise instruction behind a difference or justify relaxing
same-machine byte comparisons.

## Reproduce

See [measurement commands](METHOD.md) for the four release comparisons.
Use a full clean checkout and the pinned consumer. The archive checks
need no detector download.

```sh
study=docs/benchmarks/development284
export PYTHONPATH="$PWD"
uv sync --locked --python 3.12.16 --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
uv run --locked --no-sync python -B "$study/verify.py"
uv run --locked --no-sync python -B "$study/qualification.py"
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
node "$study/check_chart.mjs"
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python "$study/prove.py"
```

The [release check](qualification.py) runs 1,116 paired operations across
31 unit choices including unitless arrays. It also uses an aliased data and
error plane at 16,777,216 elements and one element beyond the cutoff.
Allow about 1 GiB free for these large-array checks. The supported case
must dispatch to Rust and the next size must return to Astropy.

The [seven installed test modules](upstream.py) ran in separate
[stock](stock.json) and [scoped](scoped.json) processes. Both passed 1,045
tests with the same case and outcome digest and the same three WCS warnings.
The scoped run recorded 23 accelerated uncertainty operations, 485 delegated
operations and four native medians. These counts measure test activity.
They do not estimate how often astronomers use an API.

```sh
profile=docs/benchmarks/development267/consumer
out=$(mktemp -d)
uv sync --locked --project "$profile" --python "$PWD/.venv/bin/python"
export PYTHONPATH="$PWD/src:$PWD" PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
export SOURCE_DATE_EPOCH=1483228800
for arm in stock scoped
do
    uv run --project "$profile" --no-sync --locked --with pytest==9.2.0 \
        python -B "$study/upstream.py" "$arm" "$out/$arm.json"
done
uv run --project "$profile" --no-sync --locked --with pytest==9.2.0 \
    python -B -m pytest -q tests/test_ccdproc_median.py tests/test_spatial_precision.py tests/test_uncertainties.py
bash "$study/reference.sh" "$out/cpu"
```

To rerun the optional setup-cost diagnostic, supply `LFC_FRAME` as the
absolute path to the verified `ccd.043.0.fits` from the detector runs.

```sh
cpu=$(python3 -c 'import os;print(min(os.sched_getaffinity(0)))')
taskset -c "$cpu" "$profile/.venv/bin/python" -sB "$study/overhead.py" "$LFC_FRAME" "$out/overhead.json"
```
