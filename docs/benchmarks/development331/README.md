# How fast is cosmic-ray removal on a real CCD?

[Paired timings and memory](REPORT.md) · [Protocol](METHOD.md) · [Parity argument](PROOF.md) · [Accepted inputs](../../ccdproc-spatial.md#tiled-detector)

## One call, three implementations

The full [Palomar LFC exposure](https://doi.org/10.5281/zenodo.3254683)
has 8,586,240 pixels including overscan. The original CCDProc call
took **14.49 s** and the optional Rust detector took **319.39 ms** on
one logical CPU. All runs returned the same cleaned image and mask.
The clock starts with a CCDData image already in memory.

<picture>
  <source media="(max-width: 640px)" srcset="regions-mobile.svg">
  <img src="regions.svg" alt="Stock CCDProc versus Rastropy filters and the fused Rust detector. With accelerate_ccdproc(fused_lacosmic=True), cosmic-ray removal ran 45.29× as fast as stock on 512 by 544 pixels, 48.60× on 1,536 by 1,568 and 45.47× on the full Palomar frame. The reduction guide ran 6.92× as fast as stock but took longer than with the default filters.">
</picture>

Compare times within a row. The ratio at right compares the fused
detector with stock. The two crops come from the same image. Each
size ran on its own host. Open the [interactive chart](compare.html)
locally to switch the reference to the default filters or the earlier
Rust detector and see the paired 95% intervals.

| Chart label | Python context | Work performed |
|---|---|---|
| CCDProc | No scope | CCDProc calls the original Astro-SCRAPPY detector |
| Filters | `rastropy.accelerate_ccdproc()` | Rust handles separable medians while Astro-SCRAPPY controls the passes |
| Fused | `rastropy.accelerate_ccdproc(fused_lacosmic=True)` | Rust handles detection, mask growth and pixel repair |

```python
import ccdproc
import rastropy

# Use the measured gain and noise for your detector. These values are for Palomar.
settings = dict(sigclip=5, gain=1.1, readnoise=5.0)
original = ccdproc.cosmicray_lacosmic(ccd, **settings)
with rastropy.accelerate_ccdproc():
    filters = ccdproc.cosmicray_lacosmic(ccd, **settings)
with rastropy.accelerate_ccdproc(fused_lacosmic=True) as run:
    fused = ccdproc.cosmicray_lacosmic(ccd, **settings)
print(run.detectors, run.detector_iterations)
```

## Where the change helps

All three Palomar fields needed four passes. The earlier Rust build
revisited fixed tiles around the accumulated mask. The updated
[detector](../../../rust/src/lacosmic.rs) computes smaller regions
from the latest hits. It also updates older repairs that can change
when neighboring pixels are newly excluded. A repeated hit still
counts toward the stopping decision.

Relative to [the earlier fused implementation](https://github.com/BowangLan/rastropy/commit/d81b967f9b2a77ee889f2545d3824c4c3f3973dc),
the updated detector ran **1.41×** as fast on 512 × 544 pixels,
**1.46×** on 1,536 × 1,568 and **1.49×** on the full frame.
The paired full-frame interval was 1.47–1.51×. These are comparisons
between builds on the same host. The [earlier study](../development326/README.md)
used other hosts and contributes no timings to this report.

## Where it costs time

The [CCDProc reduction guide](https://github.com/astropy/ccdproc/blob/f078a443076ad87ba4bf9250d525f0c9ff68c3cf/docs/reduction_toolbox.rst#L39-L339)
uses a 100 × 232 image and stops after a single detector pass.
It cannot save work on a later pass. Across 40 paired rounds the
31 statements took **90.31 ms** with stock, **11.84 ms** with default
filters, **11.77 ms** with the prior fused detector and **13.05 ms**
with the updated one. All three Rastropy runs also enabled
`accelerate_uncertainties(ccd_arithmetic=True)`.

The updated detector took **11.2% longer** than the prior fused build
on the full guide. The paired prior/current ratio was 0.899×
(0.895–0.902). This regression appeared mainly on the second and
third invocations of each timed batch. The study cannot attribute it
to a particular implementation cost. Use the default filters for
this example. Profile your own data before enabling fusion.

The [ten-project comparison](../../workflow-timings.md) retains the
[default detector and CCD arithmetic run](../development328/README.md).
The alternate guide run remains below 100×. Crops and individual
detector calls do not add projects.

## Check the evidence

From the repository root with Git history available, run the following
commands. Omit `--git` in a shallow checkout. The checker verifies
observation digests, dispatch, timing order and stock controls without
fetching the original exposure.

```sh
study=docs/benchmarks/development331
export PYTHONPATH="$PWD"
uv run --locked --python 3.12 python -B "$study/verify.py" --git
uv run --locked --python 3.12 python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --python 3.12 python -B "$study/panel.py" | cmp - "$study/compare.html"
uv run --locked --python 3.12 python -B -m scripts.ccd_charts --check
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
```

The [workflow](../../../.github/workflows/ccd-regions.yml) shows the
download paths, pinned builds and CPU settings used in the
[four public jobs](https://github.com/BowangLan/rastropy/actions/runs/50289634472).
With those two inputs and the locked consumer environment,
[replay.py](replay.py) runs stock and current separately and emits
the observed output digests for comparison with [local.json](local.json).
None of these measurements estimates the frequency of these workloads
among astronomers.
