# Equivalence obligations for WCSAxes overlays

The reference is Astropy 7.2.4
[CoordinateTransform.transform](https://github.com/astropy/astropy/blob/v7.2.4/astropy/visualization/wcsaxes/transforms.py)
and its `transform_non_affine` alias. The implementation is in
[Python](../../../src/rastropy/_wcs_overlay.py) and
[Rust](../../../rust/src/wcs_overlay.rs). The
[first revision](https://github.com/BowangLan/rastropy/tree/bae09bd8713e62f8422bd1d69c0b70b7122647ce)
required the shared J2000 object. The [revised scope](https://github.com/BowangLan/rastropy/tree/255be2f49c45b96a75441e427281258fa66a7502)
uses scalar TT values.

## Supported inputs and observations

* Use the [locked environment](../development264/radio/uv.lock), tested on
  CPython 3.12.16, Linux x86-64. The scope checks Astropy 7.2.4, NumPy
  2.5.5, pyerfa 2.0.1.5, selected source digests and bindings, default
  rounding, gradual underflow and selected NumPy error modes. The plotting
  dependency loads only when the scope is requested.
* Exact WCSAxes coordinate transforms, positional calls, two different
  frames among ICRS, Galactic and FK5, ordinary spherical representation
  with no attached coordinates, both axes in degrees. FK5 accepts an
  unmasked scalar Astropy Time in TT with JD part one in [2400000, 2500000]
  and part two in [−0.5, 0.5]. The intermediate FK5 for a Galactic–ICRS
  path uses the default J2000 equinox.
* A plain native double array of shape `(n, 2)`, 1 ≤ n ≤ 8,388,608,
  aligned, C or Fortran contiguous, optionally read-only. Longitude
  in [−360°, 720°) and latitude in [−90°, 90°], all finite. For other
  inputs the original call determines types, aliasing, warnings and
  exceptions. An unaligned array passed directly to the private binding
  raises `ValueError`.
* The main thread has exclusive use of the scope. Use unmodified
  dependencies, built-in unit definitions, matrix constants, graph
  edges and ordinary unmodified frame and time objects. A caller may
  replace inputs or the transform's frame between calls. Exclude concurrent
  mutation, dynamic registration, profiling, system resource failures
  and callbacks that inspect internal objects.

## Why the algorithm agrees under these assumptions

1. One stock call initializes each route, including Astropy's lazy
   initialization. Compare up to 64 input rows against the native path
   before keeping the matrices. A disagreement disables the key. This
   finite check catches configuration mistakes but cannot certify other
   coordinates. At most 16 plans live within a scope. Exhaustion sends
   new keys to Astropy. Keys preserve the two double values separately,
   avoiding a potentially lossy sum. No caller arrays, frames or output
   maps are cached.
2. Missing, invalid or out-of-range coordinates decline the complete
   active batch. Rust accepts either memory layout and produces separate
   longitude and latitude arrays in radians. On the bounded input domain
   at most one turn is needed. For a tiny negative angle, addition can
   round up to a full turn, requiring the same endpoint correction as
   [Astropy's wrapping code](https://github.com/astropy/astropy/blob/v7.2.4/astropy/coordinates/angles/core.py).
   Signed zero is retained.
3. In the supported frames the reference SkyCoord realizes the input
   as a spherical representation with dimensionless distance one. Use
   the installed ERFA `s2p`, then `rxp` for each Astropy matrix in order,
   then `p2s`. Preserve Cartesian values across the intermediate FK5 frame.
   An early prototype converted back to angles between rotations.
   A single calibration row passed while later rows differed. The
   [two-step tests](../../../tests/test_wcs_overlays.py) exercise that case.
4. Rust wraps the result into one turn and converts to degrees, returning
   a new writable, owning, C-order double array. Intermediate arrays are
   private. Original input bytes and earlier results must survive subsequent
   calls. The scope clears plans and restores both bindings in `finally`,
   leaving intervening replacements in place.

## Proof and empirical limits

[prove.py](prove.py) asks Z3 to refute 11 obligations about ideal real
wrapping, integer offsets and distinct lanes, the final short batch and
an injective representation of two 64-bit date parts. The absence of a
counterexample proves those models under their premises. It does not
prove the guards, floating-point behavior, installed ERFA implementation,
emitted machine code or all Astropy state transitions.

| Check | What the run established |
|---|---|
| [Differential sweep](qualify.py) · [counts](qualify.json) | 840 batches with 4,539,900 pairs, including 810 native calls. Five TT equinoxes, six directions, both layouts, poles and wrap boundaries. Same input bytes, output bytes, shape, type, flags and strides. |
| [Installed WCSAxes modules](upstream.py) · [stock](stock.json) · [scoped](scoped.json) | 252 passed and five skipped per process. Same ordered outcomes and 91 warnings. The scoped run recorded 199 native calls, two initial checks and two other reference calls. Skips supply no coverage. |
| [Public calls and failures](../../../tests/test_wcs_overlays.py) | Repeated calls, equinox replacement, cache capacity, forced reference, thread isolation, binding replacement, retained buffers, calibration mismatch, malformed and nonfinite inputs. |
| [Timed measurements](REPORT.md) | Four single-CPU jobs, 140 tutorial visits and 260 coordinate visits including warmups. Check same-host observations, exact products and dispatch during validation. [verify.py](verify.py) rejects 43 deliberate corruptions. |

Private graph and unit cache contents, allocation order, traceback
locations, all unobserved attributes and other platforms remain
unverified. The six-figure replay uses a different infrared observation.
Neither it nor the H I portion establishes full notebook parity.

## Reproduce offline checks

After the [example setup](README.md#use-the-same-astropy-calls), run
from the repository root. Drop `--git` if the measured commits are
absent from a shallow clone. Regenerating the reports uses archived
measurements. Repeating the benchmarks requires their original inputs.

```bash
study=docs/benchmarks/development318
uv run --locked --no-sync python -B "$study/verify.py" --git
uv run --locked --no-sync python -B "$study/results.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/charts.py" --check
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
"$py" -B "$study/qualify.py" | cmp - "$study/qualify.json"
uv run --locked --no-sync --project "$radio" --with pytest==9.2.0 python -B -m pytest -q tests/test_wcs_overlays.py
for arm in stock scoped
do
  uv run --locked --no-sync --project "$radio" --with pytest==9.2.0 python -B "$study/upstream.py" "$arm" "$out/$arm.json"
  cmp "$study/$arm.json" "$out/$arm.json"
done
```
