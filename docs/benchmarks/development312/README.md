# Gaussian line fitting on a solar spectrum

The full survey took **4.49 seconds with Astropy and 4.20 seconds with
Rastropy** on one CPU. It reads 4,057,462 prepared samples from the
[IAG solar flux atlas](https://www.astro.physik.uni-goettingen.de/research/flux_atlas/),
finds an absorption feature in each window, fits a `Gaussian1D` model
and computes the residuals. Both implementations converged in 493 of
495 windows. Both returned the same parameters, diagnostics and warnings
for the other two windows. All 495 windows contribute to the elapsed time.

## How fast is a full fit survey?

Each pair of bars uses its own time scale. Shorter bars mean less time.
The speedup is the median of 12 paired ratios. The two smaller surveys
use overlapping sections of the full spectrum. Each size ran on its own
host with an independent repeat of stock Astropy.

<picture>
  <source media="(max-width: 640px)" srcset="fits-mobile.svg">
  <img src="fits.svg" alt="Complete surveys with 4, 32 and 495 fitting windows ran 1.12×, 1.09× and 1.07× as fast as stock Astropy.">
</picture>

## Where does the speedup come from?

The first three rows below each use a prepared model on the **whole**
wavenumber grid. The bottom row is the survey above. It fits many short
windows. The first three timings measure separate operations and cannot
be added to obtain the survey time.

<picture>
  <source media="(max-width: 640px)" srcset="profiles-mobile.svg">
  <img src="profiles.svg" alt="On 4,057,462 samples, the narrow line ran 18.23× as fast, its derivatives 11.20×, the broad line 1.21× and the full fit survey 1.07×.">
</picture>

On a narrow line the exponential rounds to zero for much of the grid.
Rust checks every coordinate and skips that work on distant tails.
The optimizer still chooses trial parameters, enforces bounds, solves
least-squares problems and reports convergence. The full-atlas survey
used 6,695 native model evaluations and 5,705 derivative calls in the
validation run. Peak memory over all four tasks was 429.5 MiB for
Astropy and 389.5 MiB for Rastropy. The [timing table](REPORT.md)
also reports confidence intervals and CPU times.

## Why two builds appear here

The [first run](initial/REPORT.md) found a slowdown on a 32,768-sample
broad profile. The ratio was 0.906× [0.902, 0.919]. Every coordinate
had to be evaluated, yet the Rust code made an extra pass through the
array to search for negligible tails. If the two endpoints are inside
the region to evaluate, the revised code checks every coordinate as it
builds the exponential argument. It no longer needs the separate scan.

The [second run](REPORT.md) repeated all three sizes. On that broad
profile it measured 1.023× [1.012, 1.033]. This falls below the 5%
threshold for a gain. For the two smaller surveys, 4 of 4 and 32 of 32
fits converged, and the full jobs ran 1.122× and 1.093× as fast as
Astropy. Different runners hosted the jobs. Compare to the stock process
in the same job. These measurements do not isolate the effect of the
revision across machines.

The [protocol](METHOD.md) specifies every comparison, what each
clock includes and the decision thresholds. We checked both
builds over 234 new interpreters, including validation workers. The
[archive verifier](verify.py) recalculates the paired medians and
bootstrap endpoints and rejects 27 altered records per job. This
spectroscopy benchmark adds no votes to the [ten selected
workflows](../../workflow-mix.md).

## Use the same call

```python
import numpy as np
from astropy.modeling import models
import rastropy

x = np.linspace(-200.0, 200.0, 262_144)
line = models.Gaussian1D(0.8, 0.0, 0.2)
reference = line(x)
with rastropy.accelerate_gaussians() as run:
    accelerated = line(x)
    derivatives = line.fit_deriv(x, *line.parameters)
assert reference.tobytes() == accelerated.tobytes()
print(run.lines, run.derivatives)
```

The [model guide](../../gaussians.md#spectral-lines) includes a fitted
example. The [parity argument](PROOF.md) distinguishes the indexing
and tail bounds from empirical array and optimizer checks. The
[installed tests](upstream.json) cover Astropy and Specutils. The
[size limits](limits.json) were checked separately up to 16,777,217
samples. Those checks are independent of the performance estimates.

## Reproduce the checks

Run these commands from the repository root with a full Git clone
on Linux x86-64. Without the measured revisions available locally,
omit `--git`. Use the release build and the locked 3.12 environment.

```sh
study=docs/benchmarks/development312
uv sync --locked --python 3.12.16 --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
export PYTHONPATH="$PWD/src:$PWD"
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg
uv run --locked --no-sync python -B "$study/verify.py" --git
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/analysis.py" --initial | cmp - "$study/initial/REPORT.md"
uv run --locked --no-sync python -B "$study/charts.py" --check
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked --no-sync python -B "$study/qualify.py" --large
uv run --locked --no-sync python -B -m pytest -q tests/test_gaussian_line.py tests/test_gaussian.py tests/test_native_buffers.py
```

The [upstream observer](upstream.py) runs four installed test modules
in two fresh interpreters and checks the two reports in the second run.

```sh
consumer=docs/benchmarks/development268/consumer
uv sync --locked --project "$consumer" --python "$PWD/.venv/bin/python"
out=$(mktemp -d)
for arm in stock current
do
    uv run --locked --no-sync --project "$consumer" --with pytest==9.2.0 python -B "$study/upstream.py" "$arm" "$out"
done
```

## Repeat the measurements

Run each revision in a clean directory. The [driver](run.py) builds
its record from three fresh workers per round. The [launcher](measure.sh)
downloads the atlas, checks the source tree and builds a release wheel.
To supply an existing verified file, set `SOLAR_OVERRIDE` to its absolute
path. The SHA-256 and length checks still apply. Allow several GiB of
free memory and disk. Run the commands
sequentially to avoid competition for CPU and memory.

```sh
work=$(mktemp -d)
rev=5170f5c4183bae4cb86036c290a264d4437658ec
git worktree add --detach "$work/source" "$rev"
for tier in medium large super
do
    (cd "$work/source" && bash "$study/measure.sh" "$tier" "$work/$tier")
done
```

To rerun the initial version, use a fresh `work` directory and set
`rev=f224e23168f182c4a72ea8a1e2b8f8c526bb058c`. The archived
[initial hashes](initial/pins.json) and [revised hashes](pins.json)
identify both source sets, the jobs and the raw timing files.
