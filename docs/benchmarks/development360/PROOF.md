# Celestial WCS and projected pixel sizes

These operations describe a projection plane at the reference pixel. They
do not measure areas on the curved sky or integrate over optical distortion.
See the [scale definition](https://docs.astropy.org/en/stable/api/astropy.wcs.utils.proj_plane_pixel_scales.html)
and [area definition](https://docs.astropy.org/en/stable/api/astropy.wcs.utils.proj_plane_pixel_area.html).
The parity oracle is the installed Astropy 7.2.4 with WCSLIB 8.4.

## What runs where

| Public expression inside `rt.accelerate_wcs_axes()` | Original Astropy | Rastropy |
|---|---|---|
| `sky = w.celestial` on a fresh WCS | [Copy, generate temporary UUIDs, subset and restore metadata](https://github.com/astropy/astropy/blob/v7.2.4/astropy/wcs/wcs.py#L780-L858) | [Rust](../../../rust/src/wcs_axes.rs) uses distinct fixed labels in the private copy. The same WCSLIB copy and subsetting routines do the coordinate work. |
| `sky = w.celestial` after `pixel_to_world` | Python copies the cache of frames and component classes | [Rust](../../../rust/src/wcs_components.rs) can copy a bounded cache. Astropy's `WCS.sub` selects and restores the axes. |
| `utils.proj_plane_pixel_scales(w)` | [Matrix product](https://github.com/astropy/astropy/blob/v7.2.4/astropy/wcs/wcs.py#L3763-L3788), [squares, sum, square root](https://github.com/astropy/astropy/blob/v7.2.4/astropy/wcs/utils.py#L411-L452) | WCSLIB gets the same normalized coefficients. Rust combines the diagonal product and column norms in one small loop. |
| `w.proj_plane_pixel_scales()` | The utility followed by Astropy units | The same method calls the scoped utility. Astropy constructs each Quantity. |
| `utils.proj_plane_pixel_area(w)` | [Extract the sky WCS and compute a determinant](https://github.com/astropy/astropy/blob/v7.2.4/astropy/wcs/utils.py#L454-L512) | Only the inner `w.celestial` can change. Astropy checks the output dimension and NumPy computes the determinant. |

### Calling conventions

```python
import numpy as np
from astropy.wcs import WCS, utils
import rastropy as rt

w = WCS(naxis=3)
w.wcs.ctype = ["RA---TAN", "DEC--TAN", "FREQ"]
w.wcs.cdelt = [-0.005, 0.004, 1e6]
w.pixel_shape = (1024, 512, 64)

baseline = utils.proj_plane_pixel_scales(w.celestial)
with rt.accelerate_wcs_axes():
    measured = utils.proj_plane_pixel_scales(w.celestial)
np.testing.assert_array_equal(measured, baseline)  # [0.005, 0.004] degrees
```

Resolve the function on the module inside the block. A function bound
earlier with `from astropy.wcs.utils import proj_plane_pixel_scales`
continues calling the old code. The property is looked up at use time.
Use `python -m rastropy --scope wcs-axes --audit script.py` to see actual
routes. The local subclass `rastropy.wcs.WCS` also exposes the celestial
property directly and retains its own class on copying. The utility in
`rastropy.wcs.utils` shares the Astropy function object. Both names
resolve to the accelerated wrapper in an active block. Prefer
the scope when the exact Astropy class matters. There is no retained
matrix, result or shared WCS between calls.

## Domain and obligations

The [dispatcher](../../../src/rastropy/wcs/_axes.py) targets CPython
3.12 and the above versions with the original class, copy protocols,
method bindings and native extension. Import the standard libraries before
customizing them. Use the scope on the main thread. Its class property and
module binding are visible to other threads, but calls there run the
reference code. On exit only bindings still owned by the scope are
restored. A previously captured wrapper ceases accelerating. Nested scopes
share the outer lifetime. The environment switch
`RASTROPY_DISABLE_ACCELERATION=1` and `rt.use_backend("astropy")` delegate.

**Fresh WCS.** Exact ordinary WCS and Wcsprm objects with two through
four axes, canonical initialization state, default units policy, no SIP,
lookup tables or pixel bounds, and a list of nonnegative machine-sized
integer dimensions qualify. Extra user state, alternate construction,
changed copy registries or other implementations use the original method.
The reference discards the initial temporary WCS. Here the final object
uses the same WCSBase constructor with the selected Wcsprm. A matching
warnings context invalidates Python's warning registries. The new Python
state, shape, constructor options and coordinate data are independent.

For each output slot assume WCSLIB selects by axis type, preserves the
temporary name verbatim and restores the same order on either copy.
Assume the original random labels are distinct. Replacing *all* names on
the private copy makes the input names irrelevant to label uniqueness.
Index lookup therefore returns the same source axis even when real
names are empty, duplicated or identical to the temporary strings.
An unknown label denotes an inserted axis. When every input dimension
is zero, Astropy leaves the original internal list intact even if the
result has fewer axes. Tests cover that case and an empty selection.
Errors from copying and selecting a nonseparable WCS propagate without
another attempt.

**Cached WCS.** Astropy's own `sub` runs on a lightweight source view
that forwards names, lengths and bounds and supplies the copy operation.
The target is a real WCS. The [component copier](../../../src/rastropy/_wcs_components.py)
accepts at most one plain ICRS, Galactic or FK5 frame, depth below 20,
2,048 visits and 4,096 incoming memo entries. For FK5 the allowed exception
to ordinary scalar and container values is one exact scalar Julian epoch
on the frame's `_equinox` attribute. Rust reserves the memo position,
checks the rest of the tree and then calls the original Astropy
`Time.__deepcopy__`. This implementation ignores its memo argument and
copies both date parts. The new frame dictionary, copied state dictionary
and memo refer to that one new Time. A second reference to the epoch,
custom time state, an altered copier or an unsupported node declines
before the caller's memo is updated. Python handles the original cache in
that case. The ordinary `accelerate_wcs_copies()` block retains its earlier
domain.

**Numeric route.** The scale kernel also requires NumPy 2.5.5, ordinary
NumPy error handling and supported Linux x86-64 floating-point controls.
It reads the original getters once in order, including any WCSLIB state
updates. The exceptional incomplete-axis case continues with the
Astropy 7.2.4 exception handler. Other WCSLIB errors propagate. Out-of-range
coefficients use NumPy's original formula. The kernel accepts native
aligned contiguous float64 values with absolute value zero or in
[10⁻⁶⁰, 10⁶⁰]. It allocates a fresh writable owning NumPy array.

## Proven in the model

[prove.py](prove.py) checks 22 obligations with Z3. Each proof requires a
satisfiable premise and an unsatisfiable counterexample query. For each
allowed dimension it models index recovery, original names and lengths,
missing tags, zero lengths, C-order offsets and the diagonal product over
the reals. It also checks normal-range bounds and the binary64 effect of
adding either signed zero. A power-of-two bound of 2⁻⁴⁰⁰ through 2⁴⁰⁰
encloses each nonzero product. Rounding to nearest preserves those
representable bounds. Squaring and summing at most four terms remains
normal or zero. A zero's sign disappears on squaring.

The reasoning assumes the reference dot product rounds the one nonzero
term as binary64, NumPy sums up to four positive terms in row order and
both square roots round identically. The proof does not certify a BLAS
implementation, compiler, Python extension or WCSLIB. It also does not
prove equivalence for every cache graph or WCS header.

## Empirical checks and limits

[The differential tests](../../../tests/test_wcs_axes.py) compare buffers,
shapes, dtypes, ownership, pickles, WCS headers, world coordinates, axis
order, retries after failure, warning category and text, exceptions,
aliasing, mutation, custom callbacks and restoration. The numeric test
generates 300 examples with mixed magnitudes and signed zeros. The
[upstream runner](upstream.py) compares each test phase in separate
processes. In the locked environment both runs had 485 passes, one
expected failure and two remote cases deselected. There were six native
selections and 15 native scale calculations. Matching tests are evidence
on those examples. Unknown input distributions and other builds remain
unqualified.

Assume stable inputs, global registries, floating-point environment and
method bindings during a call. Allocation failures, entropy consumption
by UUID generation, traceback and warning locations, introspection of
temporary bindings, deliberate mutation of private state, cyclic
recursion depth and interactions with concurrent writers are outside
the claim. The tests check that an ordinary self-cycle still raises
`RecursionError`. They do not require an identical stack depth.

```sh
study=docs/benchmarks/development360
export PYTHONPATH="$PWD/src:$PWD"
uv run --locked --no-sync python -m pytest -q tests/test_wcs_axes.py
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
out=$(mktemp -d)
for arm in stock scope
do
    uv run --locked --no-sync python -B "$study/upstream.py" "$arm" "$out/$arm.json"
done
cmp "$out/stock.json" "$out/scope.json"
```
