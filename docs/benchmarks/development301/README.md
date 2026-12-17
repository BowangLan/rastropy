# Pixel-integrated Gaussian models

Use this path when your program already asks for integrals over pixels
or spectral bins. It retains the model, sample locations and quadrature
rule. Astropy evaluates a batch of Gaussian samples and Rust computes
the first integral estimate. If any bin needs more work, the original
SciPy routine handles the entire request.

* Import `discretize_model` from `rastropy.convolution` or
  `rastropy.convolution.utils` to select the path automatically.
* Keep the original Astropy and Photutils imports inside
  [`rastropy.accelerate_gaussian_integration()`](../../convolution.md#integrated-gaussians)
  or use the script launcher below. The original Gaussian kernel classes
  keep their identities. Only explicitly integrated sampling is eligible.
* Use CPython 3.12 on Linux x86-64 with the wheel versions below. Other
  builds can delegate. Run synchronously on the main thread. Consult the
  [admission checks and proof obligations](PROOF.md) before relying on
  the result. The [NumPy comparison](CPU.md) measures the effect of
  changing CPU dispatch on one machine.

## What was measured

The [results](REPORT.md) and [interactive comparison](results.html)
cover three artificial-star workloads on a real M67 plate, image
smoothing on the same plate and smoothing an SDSS spectrum.
Open the HTML file locally to switch between the same-method comparison,
the stock repeat and two alternative sampling methods.

The paired medians were **471×, 1,319× and 2,322×** for 4, 16 and
64 integrated artificial stars. The 64-star job went from a median
120.56 seconds to 52.01 milliseconds. Center sampling took 20.68 ms
and oversampling took 31.30 ms. Both changed all 64 aperture increments.
Filtering improved by **23.29×** for the image and **2.90×** for the
spectrum. Each job used a different CPU model. Compare the methods
within each job. The three ratios cannot establish scaling on a single
processor.

The artificial stars have synthetic parameters and known positions. The
timed operation includes reading the full plate, rendering the sources,
adding them and measuring the change in each 3-pixel-radius aperture.
The 4, 16 and 64 source workloads change the computational cost of
integrated rendering on the same 1,059 × 1,059 image. They do not
represent three independent fields or a survey-scale data volume. The
[benchmark guide](../../benchmarks.md) covers larger inputs. None of
these tasks replaces a [selected project workflow](../../workflow-mix.md).

The [protocol](METHOD.md) uses one logical CPU per job, warm imports and
12 balanced rounds. Scope entry and restoration are timed. Output writes
and observation checks are outside the measured region. The main speed
ratio uses integrated sampling on both sides. Center sampling and
factor-ten oversampling are available at different numerical costs.
Changing the method changes the aperture increments in this study.

## Try an unchanged script

From a checkout with Rust and uv installed, use a fresh environment.
The example imports Astropy and Photutils directly. The input is the
[Photutils M67 dataset](https://github.com/astropy/photutils-datasets/blob/8c97b4fa3a6c9e6ea072faeed2d49a20585658ba/data/M6707HH.fits).
The command fetches the current public revision. Keep `uv.lock` to
record the exact commit.

```sh
example="$PWD/examples/m67_artificial_stars.py"
(
  set -eu
  cd "$(mktemp -d)"
  uv init --bare --python 3.12 verify
  cd verify
  uv add --python 3.12 "rastropy @ git+https://github.com/BowangLan/rastropy.git" \
    "photutils==3.1.1" "scipy==1.18.1" "astropy==7.2.4" "numpy==2.5.5"
  curl -fsSL --retry 3 'https://raw.githubusercontent.com/astropy/photutils-datasets/8c97b4fa3a6c9e6ea072faeed2d49a20585658ba/data/M6707HH.fits' -o M6707HH.fits
  echo "b213e11a44a23d09ff48a42165479d21ef63620531c917020b8ff6afb0997418  M6707HH.fits" | sha256sum -c -
  uv run --locked python "$example" M6707HH.fits --count 4 --output stock.ecsv
  uv run --locked python -m rastropy --scope gaussian-integration --audit \
    "$example" M6707HH.fits --count 4 --output current.ecsv
  cmp stock.ecsv current.ecsv
  pwd
)
```

Look for four `first panel` calls in the audit. Matching ECSV files
alone cannot demonstrate that Rust ran. Set `RASTROPY_DISABLE_ACCELERATION=1`
to turn acceleration off. The verification script uses integrated sampling
by default. It also accepts `--method center` or `--method oversample`.

## Verify the published evidence

Run from the repository root. Use a clone with history for `--git`,
which compares the measured source hashes with the actual Git objects.
Omit that option in a shallow checkout. Install Node.js for the chart
checks. These commands use the archived observations without downloading
either FITS input.

```sh
study=docs/benchmarks/development301
export PYTHONPATH="$PWD"
uv sync --locked --python 3.12 --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
uv run --locked --no-sync python -B -m pytest -q tests/test_discretize.py tests/test_gaussian_integration.py
uv run --locked --no-sync python -B "$study/check_models.py"
uv run --locked --no-sync python -B "$study/check_nodes.py"
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked --no-sync python -B "$study/audit.py" --git
uv run --locked --no-sync python -B "$study/report.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/cpu_report.py" | cmp - "$study/CPU.md"
node "$study/check_chart.mjs"
```

The [CI recipe](../../../.github/workflows/ci.yml) also compares
[upstream outcomes](upstream.py) in isolated processes and checks
Photutils clipping and overlap in a locked consumer environment.
[The launcher test](check_example.py) compares standard output and
ECSV bytes on a synthetic field without network access. Passing the
path to `M6707HH.fits` runs that check with four stars on the observed
field. The script checks the audit for each method and the setting
that disables acceleration.
The [primary jobs](https://github.com/BowangLan/rastropy/actions/runs/50056977504)
used [this commit](https://github.com/BowangLan/rastropy/tree/f42246ce92dd1873172905b1632974b60ce36c66).
The [CPU comparison](https://github.com/BowangLan/rastropy/actions/runs/50060271280)
used [a later revision](https://github.com/BowangLan/rastropy/tree/9715f8d55147ea30a5af44f939229a3f372d69b4)
that added direct imports. Both used the same scoped implementation.

## Repeat the measurements

On Linux, use a full clone, `taskset`, `curl`, `unzip` and the build
tools above. These commands download the two inputs and build release
wheels. The largest stock integration runs can take many minutes. Use
a quiet machine and let each job finish. Each calls a fresh driver with
the original number of rounds. The working directory also holds the raw
cross-setting arrays for the secondary comparison.

```sh
(
  set -eu
  study=docs/benchmarks/development301
  work=$(mktemp -d)
  echo "$work"
  git clone --no-local . "$work/source"
  git -C "$work/source" checkout --detach f42246ce92dd1873172905b1632974b60ce36c66
  for task in spectrum field medium large super; do
    (cd "$work/source" && bash "$study/measure.sh" "$task" "$work/$task")
  done
  PYTHONPATH="$PWD" uv run --locked --no-sync python -B "$study/report.py" \
    --repeat "$work" > "$work/summary.json"
  git -C "$work/source" checkout --detach 9715f8d55147ea30a5af44f939229a3f372d69b4
  (cd "$work/source" && bash "$study/compare.sh" "$work/arithmetic")
  PYTHONPATH="$PWD" uv run --locked --no-sync python -B "$study/cpu_report.py" \
    --repeat "$work/arithmetic" > "$work/repeat.md"
)
```

The repeat checks require the original revisions. They allow fresh
timings, machine details and numerical hashes. A machine already using
the lower execution target may show no change in NumPy dispatch.
