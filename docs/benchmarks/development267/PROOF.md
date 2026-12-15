# Spatial median correctness

This note studies the [Rust rank filter](../../../rust/src/spatial_median.rs)
and [CCDProc adapter](../../../src/rastropy/_ccd_median.py). The arguments
assume the [supported input domain](../../ccdproc-spatial.md). They concern
ordinary calls in one process without concurrent modification of image data,
wrappers, module globals, NumPy settings or object classes.

## Mathematical equivalence of the rank algorithm

For a finite input plane, each output is the order statistic at zero-based
index ⌊s²/2⌋ in the reflected s × s neighborhood. The sizes are 3, 5, 7, 9,
11, 13 and 15. The reference is the default square, origin-zero
[scipy.ndimage.median_filter](https://docs.scipy.org/doc/scipy/reference/generated/scipy.ndimage.median_filter.html).
Its half-sample reflection repeats the edge pixel.

**Padding.** For dimension length n ≥ 1, write j = i mod 2n with 0 ≤ j < 2n.
The lookup min(j, 2n − 1 − j) generates the forward indices 0 through n−1,
then the backward indices n−1 through 0 and repeats. Thus it agrees with
successive half-sample reflections even for an axis shorter than the radius.
The radius is at most seven. For n ≥ 7 the possible exterior indices require
one reflection each, and the formula simplifies to −i−1 on the left and
2n−1−i on the right.

**Coverage.** A tile has up to 32 padded positions per axis and halo width
s−1. The output starts at multiples of 33−s. At every start it emits the
smaller of that step and the remaining length. These half-open intervals
partition each image axis without overlap. The next s−1 padded positions,
with the origin displaced by −⌊s/2⌋, provide exactly the neighborhoods
needed by those outputs. Positions that reflect to the same source pixel
remain separate padded positions.

**Order.** Sorting the padded indices by their values defines a bijection
from positions to ranks. Equal values can occupy those ranks in any order.
Within the accepted domain equal values have identical output bits. No NaN
or negative zero is eligible. All supported integers and normal binary32
values convert exactly to binary64. Selecting a stored input value and
converting back to the source dtype therefore preserves its bits.

**Window recurrence.** A bit in each column strip denotes one active
padded position. Initially the strips hold rows 0 through s−1. Moving
down one row toggles out exactly one present position and toggles in one
absent position per strip. Different strips are disjoint because padded
positions have distinct ranks. XOR of the first s strips equals their
union. Sliding right toggles out the old left strip and toggles in the new
right strip. Induction over columns and then rows establishes that every
window holds exactly the desired s² positions. Relabeling every bit by
the sorting permutation commutes with these set operations.

**Rank selection.** In increasing rank order, skip a 64-bit word only when
its population is no greater than the residual index k. Subtracting that
population leaves the same desired element in the suffix. Since every
window has s² bits and k initially equals ⌊s²/2⌋, a containing word exists.
Bisect it into blocks of width 32, 16, 8, 4, 2 and 1, retaining the low half
if k is below its population and otherwise retaining the high half and
subtracting the low population. Higher discarded bits cannot enter any
later low-bit mask. This leaves precisely the chosen bit. Mapping back
through the sorted indices returns the median.

**Bounds.** Each tile needs at most 1,024 positions, fitting in sixteen
64-bit words and unsigned 16-bit indices. The largest initial k is 112.
In the last window the last padded index is exactly
`(rows + s − 1) × (cols + s − 1) − 1`. In a nonempty image of at most
16,777,216 elements, each dimension, doubled period and signed offset
including halo fit in a signed 32-bit integer. The output index is
always below the image area. These bounds assume genuine NumPy arrays
with valid allocations.

## Executable checks and limits of the argument

```sh
uv run --locked --no-sync python -B -S docs/benchmarks/development267/proof.py
PYO3_PYTHON="$PWD/.venv/bin/python" cargo test --locked spatial_median
uv run --locked --no-sync python -m pytest -q tests/test_spatial_median.py
```

[The independent finite model](proof.py) checks all 4,144 allowed rectangular
tile geometries, including partial last tiles, and their 731,612 windows.
It uses position sets and compares the sliding recurrence against a translated
square. It checks all 40,242 valid binary split populations and residual
indices, 7,345 word-scan cases and all 126 relevant indices on axes of
length one through seven. This checks the abstract recurrences. There is
no machine-checked refinement from Rust source or compiled code to this model.

The Rust tests also exhaust all 512 binary 3 × 3 images at every supported
size, using repeated reflection and majority counting. [The independent
Python oracle](../../../tests/test_spatial_median.py) pads symmetrically
and sorts whole windows, and compares the same inputs against SciPy. These
are finite results. They give no exhaustive test of all floats, shapes,
compiler settings or hardware.

## CCDProc behavior

[CCDProc 2.5.1](https://github.com/astropy/ccdproc/blob/f078a443076ad87ba4bf9250d525f0c9ff68c3cf/ccdproc/core.py#L1715-L1845)
computes residuals, compares them with a strict threshold, optionally grows
the mask and optionally replaces flagged pixels. SciPy 1.18.1 normalizes
the masked replacement input with `np.asarray` in
[its rank filter](https://github.com/scipy/scipy/blob/v1.18.1/scipy/ndimage/_filters.py#L1927).
For an ordinary ndarray that operation exposes the original unaltered
pixel plane. When the two boxes match they therefore have identical medians.
The adapter reuses the local result only during that invocation. If no
replacement was requested it leaves all copied pixels unchanged.

The caller still sees NumPy subtraction, division and comparison at the
original dtype, including unsigned wraparound. The SciPy maximum filter
still performs mask growth. CCDProc's original CCDData path still checks
the error image, copies the object and combines any existing mask.
The [differential suite](../../../tests/test_ccdproc_median.py) observes
types, shapes, dtypes, strides, flags, bytes, masks, uncertainty parent
links, unit and metadata representations, warnings, exceptions, independent
outputs, input immutability, fallback and binding restoration.

This last part is empirical. Tests compare warning categories and messages
and exception types and arguments. Tracebacks, source line locations,
warnings registries, undocumented object caches, arbitrary user hooks,
foreign floating-point modes, allocation failures, synchronization and
CPU status flags are outside the observation boundary. The
[guide and LFC comparisons](README.md) record specific state transitions
and products under pinned dependencies. Full object-state equivalence and
a 100× project-wide speedup remain unestablished.
