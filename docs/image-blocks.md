# Detector binning and image replication

Use the Astropy call signatures with the Rastropy namespace. On an integer
image, `block_reduce` sums complete 2×2 cells and trims a trailing odd row or
column. `block_replicate` divides each binned value among the new pixels by
default. A cropped boundary cannot be reconstructed.

```python
import numpy as np
import rastropy
from rastropy.nddata import block_reduce, block_replicate

image = np.arange(35, dtype=np.uint16).reshape(5, 7)
with rastropy.capture_dispatch() as calls:
    counts = block_reduce(image, 2)
    restored = block_replicate(counts, 2)
    mask = block_reduce(image > 20, 2, np.any)

assert counts.tolist() == [[16, 24, 32], [72, 80, 88]]
assert restored.shape == (4, 6)
assert restored.sum() == image[:4, :6].sum()
assert mask.tolist() == [[False, False, False], [True, True, True]]
print(calls)
```

For surface brightness, use `np.mean` for reduction and
`conserve_sum=False` for replication. Integer sums follow NumPy promotion
and wrapping rules. Floating-point arithmetic can round. Input data must
already represent the desired physical quantity per pixel.

## Using existing code

```python
import ccdproc
import numpy as np
import rastropy
from astropy.nddata import CCDData

frame = CCDData(np.arange(1024, dtype=np.uint16).reshape(32, 32), unit="adu")
with rastropy.accelerate_blocks():
    binned = ccdproc.block_reduce(frame, 2)
assert binned.shape == (16, 16)
```

The scoped adapter temporarily changes the original Astropy module bindings
and the exact Photutils background binding when present. It is opt-in and
limited to the main thread and active context. Other threads may see a
wrapper that calls the original. An alias bound outside the scope ordinarily
keeps its original behavior. An alias captured during installation may
retain a wrapper after exit. Import clients before entering the scope.
Nested use, exceptions, external rebinding, disabled acceleration and
context isolation are exercised in [the tests](../tests/test_blocks.py).

The original NDData decorator can warn about ignored attributes. Its
array operations do not propagate CCD uncertainty, masks, units or WCS.
CCDProc handles its own container reconstruction. This adapter preserves
the client's behavior, including warnings. The classes, registries and
`reshape_as_blocks` remain Astropy's originals.

## Acceleration domain

* The measured build targets Astropy 7.2.4 and NumPy 2.5.5. The Python
  dispatcher checks those versions, selected bindings, the default
  floating error policy and the 8192-element NumPy buffer setting.
* Input must be an aligned, C-contiguous plain array with one to three
  axes, no structured fields or dtype metadata, and 1 through 2²⁸
  elements. Scalar and per-axis integer factors use Astropy validation.
  Zero, negative or invalid factors retain the reference failure path.
* The six accelerated reductions are NumPy sum, mean, nansum, nanmean,
  any and all. Eligible types are Boolean, signed and unsigned integers
  through 64 bits and binary32/64, including nonnative byte order.
  Wide integer means may require a floating copy. Buffered floating
  layouts, nonfinite totals and empty valid counts can delegate.
* Replication copies eligible Boolean, integer, floating and complex
  elements of 1, 2, 4, 8 or 16 bytes. Conserving flux excludes complex
  values and requires finite binary32/64 for floating inputs. The
  output has at most 2²⁸ elements. The additional size check charges
  at least eight bytes per element with a 2 GiB ceiling.
* Other calls run through Astropy. Set `RASTROPY_DISABLE_ACCELERATION=1`
  for a reference run. Scope entry, coercions and memory traffic can
  outweigh the benefit for small inputs.

[Results](benchmarks/development227/REPORT.md) ·
[Assumptions and verification limits](benchmarks/development227/PROOF.md) ·
[Reproduce](benchmarks/development227/REPRODUCE.md)
