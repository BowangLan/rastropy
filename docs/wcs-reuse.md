# Reusing WCS transforms for repeated image grids

## Project a grid once

Use [`rastropy.wcs.utils.pixel_to_pixel`](../src/rastropy/wcs/utils.py)
as a direct import. The function takes ordinary Astropy or Rastropy
WCS objects. It processes large grids in blocks, retains no cache
and leaves the Astropy module unchanged.

```python
import numpy as np
from astropy.wcs import WCS
from rastropy.wcs.utils import pixel_to_pixel
from rastropy import capture_dispatch

grid = WCS(naxis=2)
grid.wcs.ctype = ["RA---TAN", "DEC--TAN"]
grid.wcs.crval = [275.19583333, -16.17166667]
grid.wcs.crpix = [256.5, 512.5]
grid.wcs.cdelt = [-1 / 3600, 1 / 3600]
grid.wcs.set()
detector = grid.deepcopy()
detector.wcs.crpix[0] += 4.5
y, x = np.indices((1024, 512), dtype=float)
with capture_dispatch() as calls:
    column, row = pixel_to_pixel(grid, detector, x, y)
print(column.shape, calls)
```

For existing code use `with rastropy.accelerate_pixel_mappings():`
around calls through `astropy.wcs.utils.pixel_to_pixel`. Supply
`max_bytes=256 * 2**20` to retain complete mappings between calls.
With `reproject=True` this also covers the checked roundtrip used by
Reproject 0.21.0. Bind the function inside the block or call through
the module. The launcher enters the scope before running a script.

```sh
uv run python -m rastropy --scope pixel-mappings --audit examples/register_images.py grid.fits aligned.fits exp1.fits exp2.fits
uv run python -m rastropy --scope reproject-mappings --audit mosaic.py
```

The first command avoids caching. The second enables tiled projection
and a 256 MiB cache. A cache budget limits retained data. Total process
memory can exceed it. The result alone requires 16 bytes per position. First-pass
dispatch targets 65,536 to 16,777,216 dense binary64 positions and
undistorted two-axis TAN or SIN frames with matching ICRS or FK5 J2000
coordinates. WCSLIB computes the projections. Rust applies the frame
conversion in between. The [parity argument](benchmarks/development286/PROOF.md)
describes software versions, fallback cases, remaining assumptions
and why the reverse check is still necessary.

### Control parallel work

The direct import, scope and launcher can use up to four workers for
eligible calls on the main thread. Each worker receives at least
131,072 positions. Parallel projection starts at 262,144 positions.
The caller's CPU affinity caps the number of tasks. Without an
affinity reading the operation stays serial. Tasks use separate WCSLIB
state and temporary arrays. More workers can cost CPU time and memory.
If your pipeline already runs several processes, use the scope to set
a limit for each one. Leave inputs and WCS objects unchanged during
the call.

```python
import rastropy
from astropy.wcs import utils

with rastropy.accelerate_pixel_mappings(workers=2) as run:
    column, row = utils.pixel_to_pixel(grid, detector, x, y)
print(run.projected, run.parallel, run.max_partitions)
```

Choose an integer from 1 through 8. Set `workers=1` to keep the
serial tiled implementation. Use `None` for automatic selection.
`projected` counts successful new projections, `parallel` counts the
subset split into multiple tasks, and `max_partitions` records the
largest task count assigned to one projection. All three start at
zero. Cache hits do not increment them. See the [parallel parity
checks](benchmarks/development290/PROOF.md) and [paired measurements
including CPU time](benchmarks/development290/REPORT.md).

On smaller arrays the original operation can be cheaper. For shared
grids, compare [first, repeated and combined costs](benchmarks/development286/REPORT.md)
before enabling retention. The older scope below computes each first
mapping through Astropy and accelerates repeats only. Choose one scope
per block.

### Resample FITS images in Reproject

`reproject=True` also enables nearest-neighbor and bilinear sampling
in Reproject 0.21.0 with NumPy 2.5.5 and SciPy 1.18.1. It uses the
current image values on every call. Only the geometric mapping can
be reused. For instance, given an image HDU and a target WCS, change
the science pixels or interpolation order without clearing the mapping.

```python
import rastropy
from reproject import reproject_interp

with rastropy.accelerate_pixel_mappings(reproject=True, max_bytes=256 * 2**20) as run:
    flux, coverage = reproject_interp(hdu, target, shape_out=shape, order="bilinear")
    nearest, footprint = reproject_interp(hdu, target, shape_out=shape, order="nearest-neighbor")
print(run.sampled, run.sample_fallbacks, run.hits, run.grid_samples)
```

`sampled` counts image planes successfully processed in Rust.
`sample_fallbacks` counts calls through the installed sampling wrapper
that used the original helper. An unsupported dependency version can
leave that wrapper uninstalled, in which case both counts stay zero.
Higher interpolation orders, unsupported arrays and invalid coordinates
use the reference sampler. Set `interpolate=False` to keep the original
sampler for every plane. Both `reuse_pixel_mappings` and the direct
`pixel_to_pixel` import leave image sampling alone.

With positive `max_bytes`, a repeated full output grid can skip building
the mesh and copying the coordinates into a second array. Rust checks
every input coordinate before marking the original mapping as a regular
grid. On a matching call it reads those coordinates and samples the
current image directly. `grid_samples` counts these calls. Each also
counts as one hit and one sampled plane. Changing the image, overwriting
the first result or switching between the two supported orders does
not invalidate a mapping. Changing the WCS or output shape can.
See the [admission rules](benchmarks/development311/PROOF.md) and
[timings for repeated M17 grids](benchmarks/development311/README.md).

The kernel accepts ordinary contiguous 2D float32 and float64 images
in either byte order and 4,096 to 16,777,216 output positions. FITS
float32 sampling preserves Reproject's intermediate rounding. A dense
float64 scratch result requires eight bytes per output pixel. Other
restrictions include image size and NaN representation. See [the
complete contract](benchmarks/development291/PROOF.md) and [the
original M17 exposures](benchmarks/development291/README.md).

## Checking small fields

Reproject normally sends the projected coordinates back through the
inverse transformation to catch invalid positions. For a small, plain
TAN or SIN field you can opt into a geometric check in Rust. It reads
the actual forward pixel values and leaves them unchanged. Any tile
outside the guard goes through the existing return transformation.
The option is off by default. The [error argument](benchmarks/development352/PROOF.md)
depends on assumptions about floating-point error in the projection library.

Try the [same script](../examples/reproject_field.py) twice from a
[built checkout](../README.md#install-with-uv). It reprojects two images
of the same sky patch. The covered area stays constant and the pixel
checksum changes when the source brightness doubles.

```sh
uv run --locked --no-sync --with reproject==0.21.0 python examples/reproject_field.py
uv run --locked --no-sync --with reproject==0.21.0 python -m rastropy --scope reproject-bounded --audit examples/reproject_field.py
```

Both commands should print the same two lines. On supported builds,
the audit on standard error reports one `bounded roundtrip`, one
`repeated mapping` and two bilinear samples. The launcher allows up
to four workers and retains up to 256 MiB. To reproduce the single
worker setting used in the [M17 guide](benchmarks/development352/README.md),
choose the worker count in Python.

```python
import rastropy as rt
from reproject import reproject_interp

with rt.accelerate_wcs_headers(), rt.accelerate_pixel_mappings(
    reproject=True, max_bytes=256 * 2**20, workers=1, bounded_roundtrip=True
) as maps:
    flux, footprint = reproject_interp((image, detector), target, shape_out=shape)
print(maps.bounded_pixels)
```

`bounded_pixels` counts accepted positions in newly computed mappings.
Cache hits reuse the coordinates without adding to that count. For
measuring the change alone compare with `bounded_roundtrip=False` and
fresh inputs. Keep the scopes around all passes of the job.

## Mapping exposures to the same detector

If your loop calls [`pixel_to_pixel`](https://docs.astropy.org/en/stable/api/astropy.wcs.utils.pixel_to_pixel.html)
with the same WCS pair and pixel positions, keep a single scope open
across the loop. For example, several exposures can share geometry while
containing different measurements. Interpolate the current image each time.

```python
import numpy as np
from astropy.wcs import WCS, utils
import rastropy

grid = WCS(naxis=2)
grid.wcs.ctype = ["RA---TAN", "DEC--TAN"]
grid.wcs.crval = [275.19583333, -16.17166667]
grid.wcs.crpix = [256.5, 512.5]
grid.wcs.cdelt = [-1 / 3600, 1 / 3600]
grid.wcs.set()
detector = grid.deepcopy()
detector.wcs.crpix[0] += 4.5
y, x = np.indices((1024, 512), dtype=float)
with rastropy.reuse_pixel_mappings() as scope:
    first = utils.pixel_to_pixel(grid, detector, x, y)
    second = utils.pixel_to_pixel(grid, detector, x, y)
    print(scope.stores, scope.hits, scope.peak_bytes)
assert all(a.tobytes() == b.tobytes() for a, b in zip(first, second))
assert scope.restored and scope.retained_bytes == 0
```

For [image registration](../examples/register_images.py) and existing
[Reproject](https://docs.astropy.org/projects/reproject/en/stable/mosaicking.html)
scripts, start the scope before importing the function.

```sh
uv run python -m rastropy --scope reuse-pixel-mappings --audit examples/register_images.py grid.fits aligned.fits exp1.fits exp2.fits
uv run python -m rastropy --scope reproject --audit mosaic.py
```

The first example requires SciPy and creates a FITS extension per input
using linear interpolation of unmasked surface brightness. The second
requires Reproject 0.21.0. In Python use `reproject=True` to include its
interpolation and roundtrip bindings. Forward-only and checked results
are kept separate. No fluxes or masks enter the cache. Earlier aliases
can bypass the scope. Use a synchronous main-thread block with stable
dependencies. Avoid concurrent imports or changes to the transform graph.

The cache holds up to 64 entries and 256 MiB of payload by default.
Each stored grid costs 32 bytes per position plus the key. Use `max_bytes`
and `max_entries` to adjust the limits. The first call can cost extra.
Repeated results have fresh, shared storage for the two read-only views.
The [contract and proof limits](benchmarks/development285/PROOF.md)
cover exact native float64 grids of 8,192 to 16,777,216 positions,
undistorted TAN and SIN projections in matching ICRS or FK5 J2000 frames
and a pinned software environment. Unsupported inputs take the original
path. See the [M17 timings](benchmarks/development285/GUARD.md) for
the first call, repeat, combined cost and complete mosaic.

## Individual WCSLIB operations

When processing multiple images with the same geometry, Astropy can
compute the same pixel-to-sky or sky-to-pixel arrays repeatedly. Use a
single scope across those operations to retain WCSLIB's answers.

```python
from astropy.wcs import WCS
import numpy as np
import rastropy

w = WCS(naxis=2)
w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
w.wcs.crval = [275.19583333, -16.17166667]
w.wcs.crpix = [256.5, 512.5]
w.wcs.cdelt = [-1 / 3600, 1 / 3600]
y, x = np.indices((1024, 512), dtype=float)
with rastropy.reuse_wcs_transforms(max_bytes=32 * 2**20) as scope:
    ra, dec = w.all_pix2world(x, y, 0)
    again = w.deepcopy().all_pix2world(x, y, 0)
    print(scope.hits, scope.stores, scope.retained_bytes)
assert ra.tobytes() == again[0].tobytes()
assert scope.restored and scope.retained_bytes == 0
```

For an existing script use `uv run python -m rastropy --scope reuse-wcs-transforms --audit script.py`.
The [launcher](scripts.md) reports a Rust dispatch only for an actual
hit. Astropy retains the high-level handling of axis order, broadcasting,
coordinate objects and frame conversions. Each miss runs the original
transform. Values must be equal across calls, including signed zero bits.
There is no benefit from changed grids and there can be a cost for storing
them. Inputs and returned arrays can be modified between calls.

## Resource limits

The [2MASS M17 study](benchmarks/development269/README.md) measures
the tradeoff between retaining grids and repeating transforms.
Its [results](benchmarks/development269/REPORT.md) separate time spent
on the initial and final coadds and report peak process memory.

The scope starts empty. The default maximum is 640 MiB across 64 entries.
These are upper limits on the stored input, output and model bytes.
Each entry uses `32 × rows` bytes for two pairs of binary64 coordinates
plus the model key. The cache allocates on demand. Peak process memory
also includes allocator overhead, originals, intermediate arrays and
returned copies. `max_bytes` accepts integers from 0 to 1 GiB and
`max_entries` accepts 1 to 256. A single entry that is too large
delegates. Inserting an admissible entry evicts least recently used
entries until both limits are met. Exit clears every retained payload,
including when the program raises an exception.

Inspect `hits`, `misses`, `stores`, `evictions`, `fallbacks`, `peak_bytes`
and `retained_bytes`. A miss can yield an invalid sky position, for
example outside a SIN projection. A nonfinite output is never stored.
Fallbacks include calls that do not reach the cache.

## Supported domain and argument for equality

* Use ordinary two-dimensional Astropy 7.2.4 WCS objects, NumPy 2.5.5
  and Linux x86-64 with default floating-point controls and NumPy error
  settings. The relevant hooks are `_all_pix2world` and `_all_world2pix`.
  The inverse uses the original default solver options. The private
  matrix must be a writable, aligned, native, C-contiguous binary64
  ndarray with two columns, 8,192 through 16,777,216 rows and no dtype
  metadata. Public API conversions occur before this check.
* The [model guard](../src/rastropy/wcs/_reuse.py) requires ordinary
  RA/DEC TAN or SIN in degrees with the standard pole and projection
  conventions. It excludes unit preservation, SIP, lookup corrections,
  tabular axes, PV/PS parameters and nondefault projection bounds.
  It also checks serialization safety and inspects WCSLIB keyword slots
  for hidden distortions such as DSS and TPD. The same checksum-aware
  initialization as the reference runs before snapshotting. Its errors
  propagate. The key includes the projection and linear conventions,
  serialized header, direction, origin and exact binary values of
  reference coordinates, linear, celestial and projection parameters.
  Header text alone loses distinctions between adjacent doubles.
* For an admissible ordinary WCS assume the WCSLIB initialization detects
  relevant edits, the active linear and celestial state is determined
  by these fields, and the same library with the same controls computes
  a deterministic function of that state and the input coordinate bits.
  Astropy's [pixel transform](https://github.com/astropy/astropy/blob/v7.2.4/astropy/wcs/src/astropy_wcs.c)
  can modify its argument for origin zero. The [offset operations](https://github.com/astropy/astropy/blob/v7.2.4/astropy/wcs/src/pyutil.c)
  add one and then subtract one. Rust admits such a matrix only if
  each round trip produces the original bits. The uncorrected
  [inverse](https://github.com/astropy/astropy/blob/v7.2.4/astropy/wcs/wcs.py)
  returns the direct WCSLIB inverse before any distortion iteration.
* Under those assumptions, equality of the keys and every coordinate bit
  gives equality of the reference function arguments. The [Rust store](../rust/src/wcs_cache.rs)
  copies both matrices on insertion. Lookup checks the full bytes
  without a hash and copies the stored answer to a fresh C-order owner.
  Hence a changed caller result cannot affect a later hit. The original
  array converter constructs the views or reshapes from that owner.

This is a conditional argument. The [differential tests](../tests/test_wcs_reuse.py)
provide finite evidence for the guards, output bits, warnings, failure
behavior, mutation, layout, lifetime and restoration. Completeness of
the WCSLIB state description, checksum behavior for arbitrary combined
edits, hidden C caches, floating exception flags, memory failures and
the compiled binary remain unproved.

The [bounded state test](../tests/test_wcs_cache_state.py) runs all
625 four-step sequences of four fixed requests and a clear operation,
under six byte and entry budgets. It checks returned bits against Astropy
and membership, accounting and evictions against an ordered dictionary.
This covers every prefix in that finite alphabet. The small matrices
exercise the Rust store directly. They do not pass through the public
8,192-row guard. The [Reproject test](../tests/test_m17_coadd.py)
exercises that guard with two larger tiles, edits to image flux and
a shift to one WCS between coadds.

Enter once on the main thread in a synchronous region. Temporary
class bindings are visible process-wide. Other threads and inactive
contexts normally delegate. Copied active contexts can inherit reuse
on the main thread. Do not mutate arguments, WCS objects, methods or
numeric controls during a call. Private aliases held before entry may
bypass the scope. An externally replaced binding is left intact and
restoration failure is reported. Private introspection, timing, tracing
and arbitrary callbacks are outside the contract.
