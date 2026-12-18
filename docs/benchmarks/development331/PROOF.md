# Which pixels need another pass?

[Input contract](../../ccdproc-spatial.md#tiled-detector) · [Rust](../../../rust/src/lacosmic.rs) · [Reference tests](../../../tests/test_ccdproc_detector.py) · [Integer checks](prove.py)

## Claim and assumptions

For a request accepted by both Rust implementations, the adaptive
detector should produce the same cumulative mask, cleaned float32 image
and pass count as a detector that evaluates every pixel every time.
A declined request must still reach the reference implementation.
The [previous argument](../development326/PROOF.md) supplies the
assumptions about the pinned Linux wheels, floating-point evaluation,
fixed bad-pixel mask, copied borders, medians, 5 × 5 repair and input
ownership. The scheduling argument below assumes those local operations
are deterministic and conform to that description.

## Why the skipped work has no effect

1. **Initial state.** Both versions evaluate the whole image. The signal
   and fine-structure calculations each depend on inputs within six
   positions along each axis. The two mask expansions add two more.
   Each rectangle reads eight extra pixels on every available side.
   At a physical boundary the rectangle and image share the same edge.
2. **Repair.** Mark all current detections before computing any repair.
   Each repaired value comes from unflagged neighbors within two pixels
   or the fixed background of the initial image. Every written pixel is
   excluded from every sum. An old repair can change only when another
   pixel in its window becomes excluded. No other contributor can have
   changed, because the exclusion mask only grows. A newly flagged pixel
   can itself require repair. Thus any changed value in either plane is
   within two positions of a current detection. This also covers a switch
   to the background when the last usable neighbor disappears.
3. **Next pass.** Outside a radius of ten from the current detections,
   the complete eight-pixel input neighborhood is unchanged. No pixel
   there was detected on the current pass. Its next result must still be
   false. Inside that radius Rust reevaluates the detector with the full
   eight-pixel input margin. All distances here use the larger of the
   horizontal and vertical offsets.
4. **Induction.** The scheduled region contains every required repair
   and every possible next positive. Reevaluating extra pixels is harmless.
   Any skipped old repair repeats a previously accepted value, so it cannot
   trigger a new numeric rejection. A newly invalid repair still declines
   the native call before returning either output. Each pass has the same
   outputs and decision to continue as a full scan. In particular a
   repeated detection of an already flagged pixel still schedules work.
   A mask that stopped growing need not end the loop.

## What was checked mechanically

Rust encloses the first through last detection on each output row of a
tile and expands this strip by ten positions. It clips the results to
128 × 48 cells and keeps one bounding rectangle per occupied cell.
An empty cell has a zero exclusive end. Every new entry has strictly
positive exclusive ends. The two grids alternate so a detection cannot
alter which regions are visited in the current pass.

[Z3](prove.py) checks one-dimensional integer intervals on both axes.
Each legal output affected by a repair belongs to the enumerated range
and exactly one cell. A merged rectangle contains both inputs and stays
in its cell. Even a one-pixel rectangle has the nine input samples
required by the widest filter after padding and clipping to the image.
The Cartesian products of these results give the rectangular bounds.
As negative controls the solver finds geometric counterexamples with a
nine-pixel margin. They show the limits of the radius argument. They do
not establish that real images attain those offsets.

The proof concerns this integer model. It checks the Rust constants but
does not verify translation from the program, wheel internals, compiler
optimizations or all floating-point operations. The model uses unbounded
integers. The adapter caps the image at 16,777,216 pixels and the measured
build uses 64-bit indices. Even a full image length plus both margins
fits in a signed 32-bit index.

## Empirical evidence and gaps

* The native tests compare all cumulative masks, image and variance
  bits after every repair against a full-frame scan for 16 passes. They
  separately check clipped corners, cell seams and one-pixel tails.
* The Python tests compare both input precisions with Astro-SCRAPPY
  1.3.0. A five-pixel-wide plateau stops early. A seven-pixel-wide plateau
  keeps the detector running through pass 16. The reference's verbose
  diagnostics supply the stopping count. Ordinary calls check output
  bytes, flags, warnings, unchanged inputs and binding restoration.
  Eight seeded fields exercise separated clusters and overlapping
  repairs at cell seams. Additional cases cover unsupported parameters,
  errors and fallbacks.
* The [independent replay](local.json) checks the guide and three sizes
  from one Palomar exposure. Its observations match the
  [earlier stock archive](../development326/local.json). The
  [public measurements](REPORT.md) retain the observation digests and
  dispatch checks for every arm. This is a finite sample. The public
  tests cannot observe the reference's private variance plane.

A crowded image can keep every region active. The extra bookkeeping
can cost time, especially on short runs. Neither parity on other binary
builds nor a speedup on arbitrary sky fields follows from these checks.
