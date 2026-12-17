# Spectral moments on a real H I cube

Use [the example](../../../examples/hi4pi_moments.py) on the reduced
[HI4PI survey](https://doi.org/10.1051/0004-6361/201629178) observation
from [Learn Astropy](https://learn.astropy.org/tutorials/FITS-cubes.html).
It uses the public [spectral-cube methods](https://spectral-cube.readthedocs.io/en/latest/moments.html)
and prints the number of finite pixels for each map. The optional output
directory must be new. The example leaves invalid widths in the maps.

## Try it

From this checkout, set up a separate environment with uv, Python 3.12
and a Rust toolchain. These commands use the public Git source.

```bash
example="$PWD/examples/hi4pi_moments.py"
work=$(mktemp -d)
uv init --bare --python 3.12 "$work/demo"
cd "$work/demo"
uv add --python 3.12 "rastropy @ git+https://github.com/BowangLan/rastropy.git" \
  "spectral-cube==0.7.0" "numpy==2.5.5" "astropy==7.2.4"
curl -fsSL -o hi4pi.fits https://raw.githubusercontent.com/astropy/astropy-data/b0396162e2c42ac7c28d52665080925b9e1228e5/tutorials/FITS-cubes/reduced_TAN_C14.fits
echo "010d3ef026fa9c363f1b7c5cb4fe13b91587128f40066af57eac2ec6fbf946a7  hi4pi.fits" | sha256sum -c -
uv run --locked python "$example" hi4pi.fits --output stock
uv run --locked python -m rastropy --scope spectral-cube --audit "$example" hi4pi.fits --output current
for f in intensity centroid linewidth; do cmp "stock/$f.fits" "current/$f.fits"; done
```

Or wrap the existing calls in Python. Use a main-thread scope with the
supported versions above. `spectral-cube` is an optional dependency.

```python
import rastropy
from astropy import units as u
from astropy.io import fits
from spectral_cube import SpectralCube

with fits.open("hi4pi.fits") as hdus:
    cube = SpectralCube.read(hdus)
cube = cube.with_spectral_unit(u.km / u.s)
with rastropy.capture_dispatch() as calls, rastropy.accelerate_spectral_cube():
    intensity = cube.moment0()
    velocity = cube.moment1()
    width = cube.linewidth_sigma()
print(calls)
```

The scope accelerates orders 0, 1 and 2 along the spectral axis for
standard finite masks. It preserves automatic method selection and the
different summation orders for `cube`, `slice` and `ray`. Unsupported
data and calls use the original implementation. Check for three Rust
reductions before attributing any gain to this scope. Set
`RASTROPY_DISABLE_ACCELERATION=1` to disable acceleration. See the
[domain and proof obligations](PROOF.md) for the precise conditions.

## What was measured

[Report](REPORT.md) · [Interactive results](results.html) ·
[Protocol](METHOD.md) · [Measured revision](https://github.com/BowangLan/rastropy/tree/10b4d1cd4f6e3cc90bbe61ce3e6c61273f763411)

The automatic three-map calculation, including file reading, measured
5.11× on all 10,125,000 voxels. The one-sightline method measured 9.32×
against the same method in spectral-cube. The three cuts overlap. Each
reads the full observation. Saving files as in the example above falls
outside the timed operation. Only 17,860 of 22,500 full-field widths
are finite. The reference also produces nonfinite widths, for example
when taking the square root of a negative second moment. Matching this
behavior does not establish a physical interpretation for those pixels.

Adding the tutorial plots changes the result. The H I analysis through
the velocity plot measured 0.984× against stock, a small slowdown inside
the 5% decision threshold. The extended H I and Herschel example had
a stock / repeat-stock interval of 0.978–1.148×. Its apparent 1.082×
gain is inconclusive. The [report](REPORT.md) separates the effect
of enabling the moment scope from the combined effect of all six scopes.

The [hosted jobs](https://github.com/BowangLan/rastropy/actions/runs/50042982890)
produced [medium](medium.json), [large](large.json), [full](super.json)
and [H I tutorial](tutorial.json) records. The [IRSA download](https://github.com/BowangLan/rastropy/actions/runs/50042982890/job/154269678207)
timed out four times before a measurement could start. The [HHLI record](hhli.json)
comes from a separate local run of the same revision with the three
previously downloaded inputs checked against the protocol hashes. No
times were pooled across hosts. [Unscored local checks](local.json)
include all five jobs. Local H I rendering produced seven extra runtime
warnings. The paired runs on each machine still matched their own stock
warning sequences. The [original ESA selection](../development264/radio/README.md)
and the calibration of the substitute map remain unresolved. Neither
adaptation nor any map size supplies a new project vote.

## Audit without downloading inputs

Start at the root of a full checkout. In a shallow clone omit `--git`,
which checks the historical source files against the measured revision.
The archive checks, corrupted-record tests, proof checks and report
regeneration still run.

```bash
export PYTHONPATH="$PWD"
study=docs/benchmarks/development300
uv sync --locked --python 3.12 --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
uv run --locked --no-sync python -B "$study/audit.py" --git
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
node "$study/check_chart.mjs"
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked --no-sync python -B -m pytest -q tests/test_cube_numeric.py tests/test_native_buffers.py
```

To run the differential tests with the [radio lock](../development264/radio/uv.lock),
use the same shell. This copies the installed extension to a temporary
package so the radio environment uses its own dependency versions.

```bash
radio=docs/benchmarks/development264/radio
uv sync --locked --project "$radio" --python "$PWD/.venv/bin/python"
site=$(mktemp -d)
cp -R src/rastropy "$site/rastropy"
lib=$(uv run --locked --no-sync python -B -c 'from rastropy import _native; print(_native.__file__)')
cp -f "$lib" "$site/rastropy/"
export PYTHONPATH="$site:$PWD"
uv run --locked --no-sync --project "$radio" --with pytest==9.2.0 python -B -m pytest -q --tb=short tests/test_cube_moments.py
for arm in stock scope; do
  uv run --locked --no-sync --project "$radio" --with pytest==9.2.0 --with pytest-astropy-header==0.2.2 python -B "$study/upstream.py" "$arm" "$site/$arm.json"
done
cmp "$site/stock.json" "$site/scope.json"
```

## Repeat the timing

Use a fresh checkout of the timed code, on Linux with `taskset`, `curl`,
`unzip` and the build tools above. Each job writes raw visits and an
incremental `run.json` under its own directory. To use cached inputs,
place `cube-original.ipynb` and `hi4pi.fits` in the appropriate job
directory first. The `hhli` job also needs `hhli.fits`. Hashes are
checked before any visits. The [checksums](pins.json) identify only
the published measurements.

```bash
study=docs/benchmarks/development300
work=$(mktemp -d)
git clone --no-local . "$work/source"
git -C "$work/source" checkout --detach 10b4d1cd4f6e3cc90bbe61ce3e6c61273f763411
(
  set -e
  cd "$work/source"
  for task in medium large super tutorial hhli; do
    bash "$study/measure.sh" "$task" "$work/$task"
  done
)
PYTHONPATH="$PWD" uv run --locked --no-sync python -B "$study/analysis.py" --repeat "$work" > "$work/summary.json"
```
