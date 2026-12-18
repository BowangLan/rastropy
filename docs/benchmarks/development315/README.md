# Smoothing a HI4PI radio cube

Smoothing the full observation took **838 ms with Astropy and 388 ms
with Rastropy**. Each run starts by opening the FITS cube and ends
with a new FITS file. Shorter bars mean less time.

<picture>
  <source media="(max-width: 640px)" srcset="stock-mobile.svg">
  <img src="stock.svg" alt="Rastropy speedup over stock Astropy for spatial smoothing. 32 channels 1.63×, 225 channels 2.11×, 450 channels 2.16×.">
</picture>

## Which call changes?

The [example](../../../examples/hi4pi_smooth.py) uses the same
`SpectralCube.spatial_smooth` call and Gaussian kernel in both runs.
The callback changes. Each example below takes a cube already in memory.

```python
from astropy.convolution import Gaussian2DKernel, convolve_fft
import rastropy

kernel = Gaussian2DKernel(2.0)
options = dict(parallel=False, num_cores=1, use_memmap=False)

original = cube.spatial_smooth(kernel, convolve=convolve_fft, **options)
with rastropy.reuse_fft_kernels() as fast:
    accelerated = cube.spatial_smooth(kernel, convolve=fast, **options)
```

Stock Astropy computes the kernel spectrum and interpolation weights
on each call. In the full observation, spectral-cube skips 69 entirely
masked channels. The first remaining plane uses Astropy. On the next
380, Rust checks the invalid pixels and packs a fresh image for NumPy.
A changed kernel or missing-pixel pattern requires fresh preparation.
The original Astropy function stays available throughout.

## How much does reuse alone save?

A second callback uses only NumPy and assumes these 150 × 150 planes.
It checks mask and kernel bytes but omits general API checks. This
explains much of the gain over stock. **Rastropy did not beat this
specialized callback.** At 225 channels Rastropy was slower. The other
two differences fell below the [5% decision threshold](METHOD.md).

<picture>
  <source media="(max-width: 640px)" srcset="numpy-mobile.svg">
  <img src="numpy.svg" alt="Specialized NumPy time divided by Rastropy time. 32 channels 0.98×, 225 channels 0.94×, 450 channels 0.96×.">
</picture>

Each size had 12 paired rounds on one hosted CPU after warmup. Speedups
are medians of paired ratios, so they can differ from the quotient of
the two median times. The sizes are overlapping cuts of one observation.
This extra analysis leaves the [ten project results](../../workflow-timings.md)
unchanged. See the [times, memory and 95% intervals](REPORT.md) for
[both builds](REPEAT.md).

Every timed output matched stock on the same host. **Stock itself
differed by one float32 step in four pixels across hosts.** The
[parity notes](PROOF.md) explain how to locate the differences, reproduce
both FITS hashes and distinguish the checked properties from assumptions.

## Reproduce the comparisons

From a full Git clone with uv and Rust, check the paired records and
the source revisions. Omit `--git` for a shallow checkout.

```sh
study=docs/benchmarks/development315
export PYTHONPATH="$PWD"
uv sync --locked --python 3.12.16
uv run --locked --no-sync python -B "$study/verify.py" --git
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/charts.py" --check
uv run --locked --no-sync python -B -m pytest -q tests/test_fft_planes.py tests/test_native_buffers.py
uv run --locked --no-sync python -B "$study/upstream.py" "$(mktemp -d)"
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
```

For a fresh timing run on Linux, use a clean checkout and a separate
output directory for each size. The [driver](measure.sh) verifies the
input and builds a release wheel. It syncs the main environment without
installing the project. Run `uv sync --locked` afterward to restore it.

```sh
for tier in medium large super; do
    out=$(mktemp -d)
    echo "$tier records in $out"
    bash docs/benchmarks/development315/measure.sh "$tier" "$out"
done
uv sync --locked
```

To compare the two products directly, use the pinned radio environment
and the extension from the main environment with the same Python ABI.

```sh
study=docs/benchmarks/development315
radio=docs/benchmarks/development264/radio
uv sync --locked --python 3.12.16
uv sync --project "$radio" --locked --python 3.12.16
py="$radio/.venv/bin/python"
export PYTHONPATH="$PWD/src:$PWD"
work=$(mktemp -d)
curl --proto '=https' --retry 3 --max-time 300 -fsSL \
  https://raw.githubusercontent.com/astropy/astropy-data/b0396162e2c42ac7c28d52665080925b9e1228e5/tutorials/FITS-cubes/reduced_TAN_C14.fits \
  -o "$work/hi4pi.fits"
echo "010d3ef026fa9c363f1b7c5cb4fe13b91587128f40066af57eac2ec6fbf946a7  $work/hi4pi.fits" | sha256sum -c -
"$py" -B examples/hi4pi_smooth.py "$work/hi4pi.fits" "$work/stock.fits"
"$py" -B examples/hi4pi_smooth.py "$work/hi4pi.fits" "$work/reuse.fits" --reuse
cmp "$work/stock.fits" "$work/reuse.fits"
"$py" -B "$study/audit.py" "$work/hi4pi.fits"
uv run --locked --no-sync python -B "$study/verify.py" --file "$work/stock.fits"
```

The audit requires an eligible native build. The final reconstruction
accepts only the two observed stock file hashes. A new stock product
needs independent investigation even when the same-host `cmp` succeeds.
