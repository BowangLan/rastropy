# TESS source positions and image cutouts

[Measurements](REPORT.md) · [Interactive view](results.html) ·
[Input and timing protocol](METHOD.md) · [Proof obligations](PROOF.md)

Use `rastropy.accelerate_cutouts()` around Astropy's `Cutout2D`,
`extract_array` and `add_array` calls to speed up the repeated overlap
calculations. These objects retain their original identities. Direct
imports of `overlap_slices` from `rastropy.nddata` and
`rastropy.nddata.utils` select the same guarded path automatically.

For Photutils, enable `photutils=True`. The default center-of-mass
callback can use one native call per catalog. Import the module and
access the function through it, or import the function inside the
scope. An earlier function alias can bypass batching.

```python
import numpy as np
import photutils.centroids as pc
import rastropy as rt

image = np.arange(256.0).reshape(16, 16)
with rt.capture_dispatch() as counts, rt.accelerate_cutouts(photutils=True):
    x, y = pc.centroid_sources(image, [0.5, 7.0], [1.0, 8.0], box_size=7)
print(x, y, counts)
```

Use the scope in a synchronous main-thread region. It temporarily changes
module bindings. Use `rt.use_backend("astropy")` or set
`RASTROPY_DISABLE_ACCELERATION=1` to request the reference behavior.
The successful route records `photutils.centroid_sources` with reason
`center of mass`. A custom centroid or an unsupported layout goes to
Photutils and may still use accelerated overlap geometry internally.

## How much time did it save?

Ten calibrated images produced **542,680 centroid measurements** in a
median 795 ms, down from 18.17 s. The paired speedup was **22.79×**.
That includes the FITS reads, background subtraction, peak selection
and packing the coordinates. One image measured 9.09×. The prepared
54,268-peak call reached 247.12× over the public Photutils function
and 4.59× over a separate batched NumPy method. The 16,384-peak
job measured 84.94×. The jobs used different processors, and the
NumPy baseline ran after the three principal comparisons in each round.
See the [full results](REPORT.md) for controls, uncertainty and the
two standalone cutout workloads.

Use these numbers for the [measured revision](https://github.com/BowangLan/rastropy/tree/b50feb058d25cb9d673d7dd9271ec47f4a42ceb9)
and the tested inputs. A [subsequent adapter change](https://github.com/BowangLan/rastropy/tree/0ba3212848025050b38457a44e5a9bdf6d38b61b)
extends the coordinate types and guards optional imports. It reproduced
the seven local preflight outputs. These experiments do not exercise
the selected aperture guide and add no [workflow votes](../../workflow-mix.md).
The ability to measure centers quickly does not establish that every
peak is a star, or that any one center is scientifically accurate.

## Run the original imports

Use a checkout with Rust, uv and a Linux x86-64 Python 3.12 environment.
The [script](../../../examples/tess_centroids.py) uses Astropy, Photutils,
NumPy and SciPy. These commands download the first [MAST TESS exposure](https://archive.stsci.edu/missions-and-data/tess/data-products.html)
and compare three saved arrays on a small selection of peaks. Run from
the repository root.

```sh
study=docs/benchmarks/development302
example="$PWD/examples/tess_centroids.py"
inputs="$PWD/$study/inputs.sha256"
(
  set -eu
  cd "$(mktemp -d)"
  uv init --bare --python 3.12 verify
  cd verify
  uv add --python 3.12 "rastropy @ git+https://github.com/BowangLan/rastropy.git" \
      "astropy==7.2.4" "numpy==2.5.5" "scipy==1.18.1" "photutils==3.1.1"
  file=$(head -1 "$inputs" | awk '{print $2}')
  curl -fsSL --retry 3 "https://stpubdata.s3.amazonaws.com/tess/public/ffi/s0001/2018/206/4-3/$file" -o "$file"
  head -1 "$inputs" | sha256sum -c -
  uv run --locked python "$example" "$file" --limit 1024 --output stock.npz
  uv run --locked python -m rastropy --scope photutils-centroids --audit \
    "$example" "$file" --limit 1024 --output current.npz
  uv run --locked python - <<'PY'
import numpy as np
with np.load("stock.npz") as a, np.load("current.npz") as b:
    assert a.files == b.files == ["times", "peaks", "xy"]
    for k in a.files:
        assert (a[k].shape, a[k].dtype, a[k].tobytes()) == (b[k].shape, b[k].dtype, b[k].tobytes())
PY
  pwd
)
```

Keep the generated uv lockfile to pin the Git revision. This example
uses the first 1,024 peaks in row order. The scored prepared catalogs
use evenly spaced indices. Omit `--limit` to process all candidate
peaks and pass multiple exposures in chronological order to track them.

## Verify the published results

These checks verify the measured source hashes against Git history,
recompute intervals and compare the chart data. They need no FITS
downloads. Use a clone with history for `--git`, or omit that option
in a shallow checkout. Install Node.js to run the chart tests.

```sh
export PYTHONPATH="$PWD"
study=docs/benchmarks/development302
uv sync --locked --python 3.12 --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
uv run --locked --no-sync python -B "$study/audit.py" --git
uv run --locked --no-sync python -B "$study/report.py" | cmp - "$study/REPORT.md"
node "$study/check_chart.mjs"
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked --no-sync --with photutils==3.1.1 --with matplotlib==3.11.2 python -B "$study/check_pixels.py"
uv run --locked --no-sync --with photutils==3.1.1 --with matplotlib==3.11.2 python -B -m pytest -q tests/test_cutouts.py tests/test_photutils_centroids.py tests/test_native_buffers.py
```

The [continuous integration checks](../../../.github/workflows/ci.yml)
also compare per-test results from the installed libraries in separate
processes. The [public measurement jobs](https://github.com/BowangLan/rastropy/actions/runs/50075544782)
saved each report and printed its hash. The [local observations](local.json)
were made before scoring. The [audit](audit.py) checks them against
the archived outputs for every job.

## Repeat the timing and check the current source

Use a quiet Linux machine with `taskset`, `curl`, `unzip`, the build
tools above and several GB available for the release builds. The
largest job downloads ten FITS files totaling about 355 MB. Each
directory must be fresh. The reference catalog calls can take many
minutes. Run after the setup above from a full checkout.

```sh
(
  set -eu
  work=$(mktemp -d)
  echo "$work"
  git clone --no-local . "$work/source"
  git -C "$work/source" checkout --detach b50feb058d25cb9d673d7dd9271ec47f4a42ceb9
  for task in medium large super exposure series astropy photutils; do
    (cd "$work/source" && bash "$study/measure.sh" "$task" "$work/$task")
  done
  uv run --locked --no-sync python -B "$study/audit.py" --git --repeat "$work" > "$work/summary.txt"
  uv run --locked --no-sync --with photutils==3.1.1 --with matplotlib==3.11.2 \
    python -B "$study/check_pixels.py" "$work/series"
)
```

The repetition check permits new host details and clocks while requiring
the measured source, inputs and reference observations. The last command
runs the current implementation on those files and verifies the recorded
outputs and dispatch.
