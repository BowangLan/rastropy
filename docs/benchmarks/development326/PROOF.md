# What the detector preserves

[Native code](../../../rust/src/lacosmic.rs) ·
[Python adapter](../../../src/rastropy/_lacosmic.py) ·
[Tests](../../../tests/test_ccdproc_detector.py) ·
[Input contract](../../ccdproc-spatial.md#tiled-detector)

## Reference and assumptions

Use the unmodified [locked packages](../development267/consumer/uv.lock)
on Linux x86-64 with CPython 3.12. The wrapper checks the original
CCDProc source and SHA-256 identities of three Astro-SCRAPPY 1.3.0
extensions. The reference for borders and numeric ordering is the
installed wheel, including its Cython and C implementation. Assume the
binaries implement the bundled sources, NumPy uses its ordinary scalar
promotion and allocation rules, operations round to nearest with ties
to even, and square roots, division and binary32 casts have their usual
IEEE semantics. Assume valid storage, no concurrent writes, no allocation
failures and unmodified module globals, defaults and runtime hooks.

The [2026 measurement revision](https://github.com/BowangLan/rastropy/commit/62dc80b14d3c296662af7d61f6dc8f34fb798880)
uses these file identities inside the wheel. Check with `sha256sum`
relative to the installed astroscrappy directory.

| Source | SHA-256 |
|---|---|
| astroscrappy.pyx | `63add2a18f9f784ce574b0f3be9e56b9beb95a9b8691091ec85d7b2ee047f3c3` |
| astroscrappy.c | `18822bacc6f5a6f65708977403ed09b8e1cd0dcb7724d7c6570bcb747def9e4a` |
| utils/image_utils.pyx | `b42f6504dd030c479e49a4b28f7360a6e2d15afc449f1d1a17c8e56977364bcc` |
| utils/imutils.c | `08563a1c544aa2390e6ca96962024b84259f7c60055dabb645eb2414fd684e05` |

## Conditional equivalence arguments

**Four subpixels.** Nearest-neighbor doubling puts the center pixel C
at the four corners of a 2×2 block. With left, right, up and down
neighbors L, R, U and D, respectively, the four convolution inputs in
subtraction order are as follows. Missing neighbors contribute zero.

| Corner | Start | Subtract in sequence |
|---|---|---|
| Top left | 4C | C, L, C, U |
| Bottom left | 4C | C, L, D, C |
| Bottom right | 4C | R, C, D, C |
| Top right | 4C | R, C, C, U |

Indexing the doubled grid gives exactly these terms. Rust retains the
rounding after each subtraction, with the same exception for the top
image row, where the first two subpixels along each column pair use a
single binary64 expression before conversion to binary32. Clip each
response independently at zero. Add in table order and divide by four.
Simplifying terms algebraically could change a threshold decision.
The Rust test `expanded_grid_and_rebin` checks this construction against
explicitly addressed doubled coordinates.

**Median filters and masks.** The [rank argument](../development325/PROOF.md)
applies to the same 5, 7 and 9 element networks. The two mask stencils
OR all offsets within Chebyshev radius one, or radius two excluding
the four corners. Both copy the complete border of their own radius on
every pass. In particular, the wheel copies two border pixels for the
larger stencil despite the zero-padding description in its docstring.
OR distributes over a union of singleton masks, so singleton tests
suffice to establish the full Boolean map at each tested shape if both
implement OR and copy. The native test exhausts the basis of a 9×11
grid. There is no need to construct a saturation map when all pixels
are below saturation. If every candidate fails the first threshold
or is masked, the two subsequent growth passes also return zero.

**Tile boundaries.** The noise estimate has radius three. The positive
Laplacian has radius one. The normalized signal therefore has radius
three. Subtracting its 7-pixel median raises that to six. Fine structure
has radius two followed by four, also six. The two growth operations
add at most two. Every retained output thus depends only on an
eight-pixel halo and the already computed, fixed exclusion mask. At
a physical image edge, a tile uses that same edge. At an artificial
edge, the full required window is present for every retained value.
Even a one-pixel final tile has at least nine samples per dimension
after the halo is added. Halo outputs are discarded.

All tiles read the same images during one iteration. Accumulating flags
cannot change either image until every tile finishes. After iteration
one, a tile without any cumulative flag in its halo or interior cannot
contain a previous detection and no pixel in its dependence region
could have been repaired. By induction its unchanged detection result
is empty. Including newly set flags in the skip check can only cause
additional work. The stopping condition counts any current detection,
including detections already accumulated. It does not require new bits.

**Repair.** The 5×5 repair neighborhood excludes all cosmic rays and
bad pixels. Repair writes only flagged pixels at least two pixels from
the image edge. No repair can change a later sum. The two planes share
the same surviving neighbors. Sums are accumulated in row order in
binary32, then divided in binary64 and rounded to binary32 as in the
generated C. For an empty surviving window the detector uses the
initial unmasked lower middle element at index floor((N−1)/2). Rust
computes it lazily from the unchanged input. Adding the same finite
read-noise variance and rounding is monotone, so the lower middle of
the variance distribution is the transformed lower middle of the
intensities, even with ties.

## Empirical checks and gaps

The tests compare output bytes, shape, dtype, strides, flags, CCDData
units and metadata, uncertainty ownership, input preservation, repeated
edits, warning text, standard output and selected exception types and
messages. They cover multiple tile boundaries, all four corners, an
empty repair neighborhood with distinct middle ranks, and the adjacent
representable values around both signal and contrast cutoffs. The
upstream injected field is also run via the public package binding.
The [paired records](REPORT.md) include independent reference workers,
all intermediate assignments in the reduction guide, and final pixels
and flags for the observed Palomar frame. The [offline check](verify.py)
rejects corrupt timings, missing calls, changed schedules and differing
outputs. It checks the previous independent stock digests as well.

These are empirical observations. The dependency argument establishes
sufficiency of the halo assuming the component maps above. No machine
proof covers the full floating-point detector, compilers, all admitted
arrays, all CPU configurations or Python library behavior. Direct
imports can bypass the fused binding. The identity of the temporarily
wrapped package attribute, traceback frames, timing, memory allocation,
floating-point status flags and profiler activity are outside the
equivalence claim. The original detector's behavior on an empty
unmasked population is outside the native contract. Do not infer
scientific accuracy for a new instrument from software agreement.
