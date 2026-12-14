# Coordinate and WCS deep copies

Many high-level callers copy a WCS with its cached celestial frame.
A small image can carry substantially more Python metadata than pixels.
This path accelerates the copy and leaves the coordinates, counts, and
projection math to the original code.

```python
import numpy as np
import rastropy
from astropy.nddata import Cutout2D
from astropy.wcs import WCS

image = np.zeros((256, 256))
w = WCS(naxis=2)
w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
w.wcs.crpix = [128, 128]
w.wcs.cdelt = [-0.01, 0.01]
w.array_shape = image.shape
w.pixel_to_world(127, 127)  # populate the normal Astropy cache

with rastropy.accelerate_frame_copies():
    stamp = Cutout2D(image, (118, 120), 33, wcs=w)

assert stamp.wcs.wcs is not w.wcs
assert stamp.wcs.array_shape == (33, 33)
```

With `from rastropy.wcs import WCS`, the local subclass automatically
dispatches its own deep copies. That route leaves the original WCS class
and copy registry alone. The scope enables callers that already use
Astropy, including bound imports of `copy.deepcopy`. No user data or
memo survives in a Rastropy cache. `use_backend("astropy")` and
`RASTROPY_DISABLE_ACCELERATION=1` disable the optimizations.

## Observable effects

Use the scope on the main thread in a synchronous region. It temporarily
sets Python's exact-class deep-copy dispatch entries for Astropy ICRS
and Galactic, and replaces Astropy WCS's deep-copy method. Existing
registered frame handlers prevent installation. Inner scopes reuse an
outer installation. An owner token checks the context and thread.
An independent context or thread follows Python's copy protocol, though
the installed bindings remain visible process-wide. Contexts inherited
on the same thread can share the owner's fast path while it is active.
Exit retires the token and restores the bindings it still owns, including
on exceptions. A method bound before entry can bypass the optimization.

## Conditional argument for the Rust metadata helper

Assume CPython 3.12 with its stock `copy` implementation, Astropy 7.2.4,
ordinary class definitions, unmodified unit identity copying, and a
stable input graph. CPython identity keys equal object addresses during
the call. Assume sufficient memory and recursion headroom and no
interleaving hooks, asynchronous interruption or concurrent mutation.

* Only a plain representation dictionary with 1–64 exact ABCMeta
  keys and exact two-field dictionaries is admitted. Each `names` or
  `units` sequence is a plain tuple or list with 0–16 exact strings,
  None or ordinary Unit or CompositeUnit instances. Every leaf and
  key retains its identity. A tuple retains its identity by the CPython
  tuple-copy rule. No memo entry is made for these immutable results.
* Preflight checks all nodes before any memo write. A plain caller memo
  may have up to 4,096 exact integer keys. Any prior key for a graph
  node declines the path. Its keep-alive list, if present, must be a
  distinct plain list. Refusal hands the graph to the original copier.
* Induct on dictionary traversal in insertion order. At the first visit
  of a mutable node both algorithms allocate a fresh container and
  register it in the memo. Children either have the identities above,
  are copied by the same rule, or resolve to the same earlier copy via
  the memo. The schema bounds depth and rules out back edges. After
  children, both retain the source in the memo's keep-alive list. The
  order of memo insertions, retained source objects and sharing between
  outputs therefore agree, up to the identities of fresh allocations.
  Aliases with other frame fields resolve through the same caller memo.

This argument applies to the graph transformation. It assumes the
implementation checks its stated domain. It does not prove the FFI,
surrounding Python protocols or all object graphs correct.

## Empirical obligations and residual risks

The Python frame path keeps the stock reduction and reconstruction
order and delegates payloads, including arrays and masks. Ordinary WCS
copies skip initializing a temporary blank two-axis pipeline, reproduce
its initial dictionary order and warning-filter invalidation, and use
the same WCSBase initialization, state snapshot and per-value memo.
Distorted WCS objects and subclasses follow the reference constructor.
No claim is made for allocation counts, tracing or stack inspection,
hostile descriptors, modified internals, memory exhaustion, concurrent
hooks, or arbitrary third-party instances with side effects. Global
warning-filter changes have the same threading limitations as Astropy.
WCSLIB internal state beyond tested observations remains unproved.

[The tests](../tests/test_frame_copy.py) compare alias graphs, memo
and retention order, masks, serialization failures, warnings, numerical
transforms, mutation isolation, cutout edges, exceptions and restoration.
[The full recipe and cutout study](benchmarks/development255/REPORT.md)
separates selected-state comparisons from byte and timing evidence.

