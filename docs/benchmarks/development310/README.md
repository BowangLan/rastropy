# SunPy differential rotation on one CPU

The complete [SunPy example](https://github.com/sunpy/sunpy/blob/b97a28db6e47fbc38369fb49b59162fb7e310aee/examples/differential_rotation/reprojected_map.py)
took **6.25 s with Astropy and 4.25 s with Rastropy**. That saves about
two seconds from opening the local FITS file through rendering both figures.
The median within-round speedup was **1.475×** (95% interval 1.463–1.486×).
Only this first row counts toward the [project goal](../../workflow-mix.md#solar-differential-rotation).

<picture>
  <source media="(max-width: 640px)" srcset="solar-mobile.svg">
  <img src="solar.svg" alt="On the corrected build, the whole SunPy example ran 1.47× as fast as Astropy. Adding the observer had unstable stock timings for 1,048,576 positions. It ran 1.27× as fast for 4,194,304 positions and 1.31× as fast for 16,777,216.">
</picture>

The last three rows time a single addition on prepared coordinates.
The 1×1, 2×2 and 4×4 grids sample each pixel of the same 1024² SDO/AIA
171 Å observation. Compare bar lengths within a row. An unstable row
means the two Astropy runs disagreed beyond the 5% tolerance. Its
times remain visible and we withhold the speedup.

[Wall time, CPU time and memory](REPORT.md) ·
[Protocol and image credit](METHOD.md) · [Parity and limits](PROOF.md)

## What changed in the implementation?

```python
# positions and observer are astropy.coordinates.CartesianRepresentation objects.
import rastropy

reference = positions + observer
with rastropy.accelerate_geometry(workers=1):
    shifted = positions + observer
```

Astropy combines the components and constructs a representation from
the results. The [Rust kernel](../../../rust/src/geometry.rs) converts
the right operand to each left unit and writes into three independent
output arrays. The [Python wrapper](../../../src/rastropy/_geometry.py)
checks types, shapes, units and bindings. Unsupported cases use Astropy.
See the [runnable subtraction example](../../solar-geometry.md).

The comparison against [the previous Rastropy build](https://github.com/BowangLan/rastropy/tree/fc711eef48cd57051ff62a2a1465ad7b260c2ff8)
isolates the effect of adding this path to the existing geometry scope.
The new build handled 33 additions and 11 subtractions in the gallery.
The two larger additions ran **1.187×** and **1.318×** as fast as before.
For the complete gallery the incremental change was **inconclusive**
at 1.023× (0.984–1.032×). Existing Rust paths already accelerated 86
rotations, 51 conversions, 160 longitude wraps and 11 norms.

## Two runs, two machines

* The [initial build](initial.json) on AMD passed the gallery comparisons.
  A separate unit sweep caught a `ValueError` for conversions between
  millimeters and megaparsecs in both directions. Neither appears in
  this example. The largest addition took 256 ms against 136 ms for
  Astropy. All three prepared grids failed the repeat check on that host.
* The [corrected build](measurements.json) on Intel expanded the scale
  guard and passed all 81 ordered length-unit pairs. The chart shows
  this run. Hardware and builds both changed. The difference between
  runs cannot be attributed to the scale change.

Within each run, Astropy and both scoped builds agreed on the checked
observations, including warnings. Both hosts produced identical hashes
for three map arrays, two rendered figures and all nine translated
components. Stock Astropy emitted seven warnings on the first host and
one on the second. The 28 intermediate checkpoints were observed only
in preflight. These comparisons give empirical evidence for this input.

## Reproduce

In a full clone, verify both archives and regenerate the report from
the repository root. The [manifest](pins.json) records the source and
result hashes for each measured revision. Omit `--git` in a shallow clone.

```sh
uv sync --locked --python 3.12.16 --extra parquet \
  --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
study=docs/benchmarks/development310
export PYTHONPATH="$PWD"
uv run --locked --no-sync python -B "$study/verify.py" --git
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/charts.py" --check
uv run --locked --no-sync python -m pytest -q tests/test_cartesian_translation.py tests/test_native_buffers.py
uv run --locked --no-sync python -B "$study/qualify.py" --large
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
```

The full size check uses three 512 MiB output arrays plus input and
temporary storage. Omit `--large` for a smaller boundary check. The
verifier checks 36 processes and 144 observations per archive, exercises
21 deliberate corruptions and tests suppression of both performance
judgments when the stock repeat is unstable.

As an independent check on the 10,000-draw estimates, the verifier
counts all 16,777,216 ordered bootstrap resamples of eight rounds.
It groups them into 6,435 sorted draws and weights each by its number
of permutations. Using exact ratios of the integer clocks, it recovers
all 24 paired medians and their percentile limits to the three decimals
in the report. This checks the calculation for the measured rounds.
It cannot establish how well eight rounds represent other machines.

For new timings on Linux x86-64, use the measured source in a fresh
worktree. The [driver](measure.sh) needs network access for the pinned
public example, data and packages. It builds both release wheels and
runs the [locked SunPy environment](../development279/consumer/uv.lock).
Keep the output directory separate from the published data.

```sh
work=$(mktemp -d)
git worktree add --detach "$work/source" 0ebcedfeb619487ee1bc23b2b80f64d3bc411fc1
(cd "$work/source" && bash docs/benchmarks/development310/measure.sh "$work/output")
```
