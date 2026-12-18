# Plotting contract and limits

[Python scope](../../../src/rastropy/_plot_legends.py) ·
[Rust counter](../../../rust/src/plot.rs) ·
[Solver checks](prove.py) · [Differential tests](../../../tests/test_plot_legends.py)

## What can change

This optional scope targets Matplotlib 3.11.2 as used by Astropy WCSAxes
and Lightkurve. It applies to other Matplotlib figures drawn in the scope
too. No coordinates or data are cached across draws. No Astropy
coordinate calculation, WCS, transit fit or plotting backend is replaced.

* [Matplotlib's legend loop](https://github.com/matplotlib/matplotlib/blob/d3ca9172e392048ec242b90e8423e88d1a3000b2/lib/matplotlib/legend.py#L1180-L1213)
  evaluates possible positions in order, penalizes overlap, stops on
  zero and prefers the lowest index on ties. Matplotlib still runs that
  loop, transforms paths and scatter offsets and draws every artist.
* [The original offset collection](https://github.com/matplotlib/matplotlib/blob/d3ca9172e392048ec242b90e8423e88d1a3000b2/lib/matplotlib/legend.py#L969-L1006)
  extends a list with rows of display coordinates. Every candidate
  converts that list back to an array. For ordinary line and scatter
  artists the scope can keep a single array or concatenate multiple
  arrays once. Direct calls to the private collection method retain
  their original list. The packed result is used only from the verified
  placement loop. Other relevant artist types, including patches, use
  the original collection method.
* [The reference counter](https://github.com/matplotlib/matplotlib/blob/d3ca9172e392048ec242b90e8423e88d1a3000b2/lib/matplotlib/transforms.py#L584-L602)
  counts pairs within an open rectangle. This second optimization also
  works on prepared path vertices or direct calls. It takes an ordinary
  Bbox and a positional argument of exactly type ndarray, aligned
  C-contiguous native binary64, with two columns and 256 through
  16,777,216 rows inclusive. Calls with other signatures, incompatible
  arrays and unsupported floating-point settings use Matplotlib.
  The original empty-input case returns a Python integer. A successful
  fast call returns a NumPy index-sized integer on the measured systems.

## Conditional equivalence

Assume the pinned CPython, Matplotlib and NumPy implementations, standard
unmodified axes and artists, ordinary transformations, no mutation or
concurrent writes during a call, standard IEEE arithmetic, no allocation
failure and no extension or tracing hook that observes private temporary
objects. The supported path checks the two Matplotlib files, active
functions, context, thread and live method identities. This is a guard
against known changes and cannot detect arbitrary in-place patching.
No custom transform that reuses scratch rows, emits observable iteration
effects, changes the children during a draw or inspects the private
call stack is covered. The scope uses CPython frame inspection, which
can trigger an auditing event.

1. For ordinary binary64 display arrays, extending a list with the first
   axis and then converting that list to a numeric array preserves the
   sequence of coordinate pairs. Concatenating these arrays along the
   first dimension gives the same values in artist order. The only
   consumer is the stock placement loop. No caller receives the packed
   array. Line paths and point transforms run in original order.
2. Matplotlib supplies the componentwise minimum and maximum from the
   current box, including reversed axes. For each component `x`, a
   point contributes only when `low < x` and `x < high` hold. Both
   comparisons are ordered. Equality on either edge, a NaN in a
   comparison or an infinite input coordinate excludes the point.
   Requiring both components matches the row reduction. This also
   handles degenerate, inverted and unbounded rectangles.
3. In AVX2 lanes ordered x0, y0, x1, y1, each true mask is all ones.
   Intersect lower and upper comparisons, broadcast each y lane in
   its pair and intersect again. Subtracting the result from the
   accumulators increments the even lanes exactly for accepted pairs.
   The odd lanes are ignored. Induction over pairs of rows starting at
   zero gives the scalar count. A final unpaired row uses the same
   predicate. The length cap prevents overflow in either selected
   lane or the index-sized sum. On other supported CPUs the scalar
   implementation handles the entire input.
4. Given equal paths, boxes and other overlap terms, equal counts yield
   identical candidate penalties and decisions at each step. The
   original early exit and tie ordering therefore give the same
   legend coordinates. The placement loop itself still produces its
   elapsed-time warning when its own threshold is exceeded. Wall-time
   dependent warnings may differ across runs or implementations. The
   ZTF benchmark explicitly requests `loc="best"`.

The [solver](prove.py) checks ordered comparisons in binary64, both
64-bit mask updates, the length bound and one induction step of the
placement decision. It checks satisfiability before each implication.
It does not prove the compiler, hardware, NumPy coercion, equivalence
of every transform or rendering on another machine. The scalar and SIMD
implementations also have a [Rust differential check](../../../rust/src/plot.rs).

## What was observed

* [Boundary measurements](limits.json) compare public calls on read-only
  arrays filled with random binary64 encodings, including non-finite
  values. Byte hashes, returned types and counts matched at both size
  limits and one row outside each. The independent [Python tests](../../../tests/test_plot_legends.py)
  check dense and unsupported arrays, exceptional calls, edge
  coordinates, modified artists, masked points, multiple collections,
  WCSAxes, log axes, warning sequences, figure state, context isolation
  and restoration even after an exception or replacement binding.
* The installed Matplotlib wheel lacks its baseline images. An initial
  stock attempt without them had 18 missing-reference failures. We
  retrieved the [matching Matplotlib source](https://github.com/matplotlib/matplotlib/tree/d3ca9172e392048ec242b90e8423e88d1a3000b2/lib/matplotlib/tests)
  and confirmed byte equality of the two test modules and conftest.
  With those baselines [stock](stock.json) and [scoped](current.json)
  each had 201 passes, 7 skips, no deselections and no recorded warnings.
  Three PDF and three SVG cases need Ghostscript or Inkscape. One needs
  TeX. All 25 generated PNG hashes matched. The observer keeps module
  names, test names and parameters, removing only the different scratch
  directory prefixes. Restoring those prefixes reproduced both earlier
  raw case hashes. Rust handled eight counts and four offset collections
  used packed arrays.
* The [local ZTF comparisons](sky/local.json) and [hosted jobs](REPORT.md)
  agree on all PNG and RGBA hashes, coordinates, source bytes, masks,
  bounds, stale flags and counts. Both local arms recorded six identical
  NumPy formatting warnings per size. Neither hosted arm nor its repeat
  emitted those warnings. Their cross-host cause remains unresolved.
  The verifier checks each environment's warning sequence separately.
  The [full-field image](sky/field.png) is the local stock PNG and its
  bytes match all hosted visits for that size.
* The [Kepler observer](../development215/notebook/check_saved.py)
  compares cells, array blobs, displays and streams. The recorded
  observations exclude per-cell clocks. The notebook uses the cached
  query and 17 local products. Network timing, all undocumented caches
  and the full hidden state of a live notebook server remain outside
  the comparison. See the [earlier digest caveat](../development339/README.md#lightkurve-transit-search).
