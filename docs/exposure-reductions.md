# Clipped image statistics and CCDProc combination

Given a cube of exposures with the same detector grid, compute the
clipped mean, median and standard deviation at every position.

```python
import numpy as np
from rastropy.stats import sigma_clipped_stats

cube = np.random.default_rng(243).normal(1200, 3, size=(6, 256, 256))
cube[0, 32, 24] += 800
mean, median, std = sigma_clipped_stats(
    cube, axis=0, cenfunc="mean", sigma=2, maxiters=1
)
assert mean.shape == median.shape == std.shape == (256, 256)
```

For eligible finite stacks the local function clips and calculates
all three statistics in one Rust call. Both `cenfunc="mean"` and
the default `cenfunc="median"` work with either `stdfunc="std"`
or `stdfunc="mad_std"`. The Rust code only tiles across independent
positions, preserving the frame order for the final reductions.
After a decline, the existing [two-stage path](sigma-clip.md#exposure-stacks)
can still accelerate part of the call. It reuses the clipped data so
the function does not repeat clipping warnings.

To keep original imports, including existing instances, use this scope.

```python
from astropy.stats import SigmaClippedStats
import rastropy

with rastropy.accelerate_sigma_clip() as run:
    clipped = SigmaClippedStats(cube, axis=0, cenfunc="mean", sigma=2, maxiters=1)
    master = clipped.mean()
    uncertainty_per_sample = clipped.std(ddof=1)
print(run.stacks, run.reductions)
```

The scope also covers `sum()`, `median()` and `var(ddof=...)`. Each
method rereads the current `data` and `axis`. No array is cached between
calls. A bound method saved before entry keeps its original implementation.

## Original CCDProc calls

The same scope also accelerates [spatial median filtering and cosmic-ray
cleaning](ccdproc-spatial.md) on individual CCDs. The `spatial_medians`
counter tracks those filters separately from stack reductions.

Install CCDProc separately in the environment that runs your analysis.
For the tested profile use the [consumer lock](benchmarks/development243/consumer.lock.txt)
with [its pyproject](benchmarks/development243/consumer.toml.txt).
Create new copies named `uv.lock` and `pyproject.toml` in a separate
directory, then use `uv sync --locked`. See the
[replay instructions](benchmarks/development244/REPRODUCE.md) for
the wheel installation. Importing Rastropy requires no CCDProc package.

```python
import ccdproc
import rastropy
from astropy.nddata import CCDData

frames = [CCDData(frame, unit="adu") for frame in cube]
with rastropy.accelerate_ccdproc() as run:
    bias = ccdproc.combine(
        frames,
        method="average",
        sigma_clip=True,
        sigma_clip_low_thresh=2,
        sigma_clip_high_thresh=2,
        mem_limit=400_000_000,
    )
print(bias.unit, bias.uncertainty.array.shape, run.combinations, run.fused)
```

This scope includes `accelerate_sigma_clip()`. Use one or the other,
without nesting. Both require main-thread entry and a fresh scope per
use. The class method descriptors are temporarily replaced while the
scope is active. Other threads and fresh contexts retain stock behavior.
A conflicting replacement is left in place and raises at teardown.
Use `with rastropy.use_backend("astropy"):` to force delegation, and
`with rastropy.capture_dispatch() as calls:` to audit native work.

The scope temporarily installs a shared function at `ccdproc.combine`
and `ccdproc.combiner.combine`. Each eligible call increments `fused`
and `combinations` once, and `stacks` once if clipping is enabled.
The [adapter](../src/rastropy/_ccd_stack.py) accepts a plain list of
2–64 equally shaped two-dimensional `CCDData` images with standard
matching units, simple metadata and optional boolean masks or float64
`StdDevUncertainty`. Images must share a native dtype from uint8, uint16,
int16, uint32, int32, float32 and float64. It accepts C-order frames
and contiguous rows of cropped images. Cropped inputs may require
contiguous copies. The output has a float64 data plane, a mask and a
linked uncertainty. It inherits a copy of the first image's metadata.

Use the default NumPy reducers in CCDProc 2.5.1 without Bottleneck.
Choose `method="average"`, `"median"` or `"sum"` and optional
`sigma_clip=True`. With clipping, bounds use **all** finite values.
Existing masks are combined with rejected samples afterwards.
The whole-list path uses 512-position Rust tiles with a fixed upper
bound on scratch memory. `mem_limit` between 1,000,000 and 10¹⁸ bytes
is accepted subject to layout checks. The CCDProc chunk-count log
is preserved. Total process memory can exceed this estimate, including
output arrays, input conversion, the first image copy and runtime overhead.

Earlier `from ccdproc import combine` aliases keep CCDProc's loop.
They can still call accelerated [Combiner](https://docs.astropy.org/projects/ccdproc/en/latest/api/ccdproc.Combiner.html)
methods `average_combine()`, `median_combine()` and `sum_combine()`.
These use a float64 stack, increment `combinations` per successful
tile and set `NCOMBINE` on the returned tile. File paths, direct output
files, scaling, weights, custom callbacks, WCS, flags, PSFs and other
configurations keep the original outer function.

With `N` retained samples, the average uncertainty is the population
standard deviation divided by `sqrt(N)`. The sum multiplies that
result by `N`, in that order. Median uncertainty is the median absolute
deviation times `1.482602218505602` divided by `sqrt(N)`. A successful
native output has at least one retained sample per position and a false
mask everywhere. CCDProc handles all-missing positions and their warnings.

## Common numerical limits

| Property | Supported fast path |
|---|---|
| Runtime | Astropy 7.2.4 and NumPy 2.5.5, Linux x86-64, standard error policy, buffer size 8,192 and masked exceptions, nearest-even rounding, gradual underflow |
| Stack | Exact native aligned C-contiguous float64 ndarray, no dtype metadata, 2–4 dimensions, leading axis 0 or `-data.ndim` |
| Shape | 2–64 frames, at least 1,024 trailing positions, 4,096–67,108,864 total values |
| Values | Signed zero, magnitudes from 10⁻¹⁰⁰ to 10¹⁰⁰, quiet NaNs or the separate CCDProc mask |
| Variance | Built-in integer `ddof`, nonnegative and below the valid count at every position |
| Local summary | No explicit mask or mask value, `grow=False`, named mean or median center, std or mad_std scale, 1–1,000 passes or `None` |
| Fused inputs | Finite values only, float32 zeros or normals, effective thresholds from 10⁻⁶ to 10⁶. The CCDProc whole-list path converts samples to float64 before clipping. |

The [Rust reducer](../rust/src/exposure.rs) holds the GIL for the
entire read. Do not mutate buffers from native code or modify library
bindings concurrently. Empty lanes, infinities, signaling NaNs,
unsupported layouts and incompatible error policies delegate. Performance
depends on the case. The [measurements](benchmarks/development244/REPORT.md)
and [proof notes](benchmarks/development244/PROOF.md) cover the tested build.
