# Equality contract for repeated celestial mappings

[Astropy implementation](https://github.com/astropy/astropy/blob/v7.2.4/astropy/wcs/utils.py)
· [Reproject roundtrip](https://github.com/astropy/reproject/blob/v0.21.0/reproject/_wcs_utils.py)
· [Python admission](../../../src/rastropy/wcs/_mapping.py)
· [Rust storage](../../../rust/src/wcs_cache.rs)

## Eligible work

The reference operation is Astropy 7.2.4 `pixel_to_pixel(a,b,x,y)`,
or Reproject 0.21.0 `pixel_to_pixel_with_roundtrip(a,b,x,y)`. The
second operation also maps the result back to the input system and
can mark an invalid mapping with NaN. Reuse stores **only the output of
the requested operation**. A forward map cannot answer a roundtrip call.
Reproject still interpolates the current science data on every pass.

The scope requires exact WCS instances with ordinary, undistorted
two-axis RA and Dec SIN or TAN models in degrees. Both frames must be
ICRS or both FK5 at TT Julian year 2000. There are no pixel bounds.
The frame mapping registry, selected classes, component callbacks, units,
graph edges and method bindings must pass their guards. The WCS
[model checks](../../wcs-reuse.md#supported-domain-and-argument-for-equality)
include WCSLIB initialization, header serialization safety and exact
binary model fields. A decimal header alone can lose a one-bit edit.
The same limitations on C state and checksum detection apply here.

**Representation changes.** After the initial timing run, mutating
`world_axis_object_classes["celestial"][2]["frame"].representation_type`
to `"cartesian"` on the input WCS exposed a stale hit. Astropy raised
`ValueError`, while the initial implementation returned the previous
result. This changes the SkyCoord constructor without touching the
FITS model. The corrected admission checks the actual representation
and differential on both frames, and delegates unless they are the
default spherical classes. Regression tests edit each end, check
exceptions and ordinary outputs, then restore the original classes
and check the next hit. No frames were edited during timing.

Coordinates must be plain, native binary64 arrays of the same shape,
C contiguous, aligned, with no dtype metadata. They may be read-only.
Accept one or two dimensions, no dimension of length one, and 8,192 to
16,777,216 positions. NumPy 2.4.6 and 2.5.5 are admitted on Linux x86-64
with default error settings and the floating-point guard enabled. The
observed mosaics use 2.5.5. Only a finite grid giving two read-only
columns of a common owning, aligned, writable C-order matrix can be stored.
In particular, partial projections with NaNs are never stored. A miss
invokes the original function, including any failure. Unsupported calls
are delegated. WCSLIB initialization errors from inspection can propagate
directly. An invalid projection can therefore have a different traceback.

## Conditional argument for a hit

1. The key starts with a one-byte operation identifier, dimension count,
   four bytes for the first length and four bytes for the first model
   length. Two model descriptions follow in order. Equal prefixes and
   payloads imply equal operation, rank, first dimension and splits.
   The stored column lengths and this first dimension recover the
   remaining dimension. Reversing the WCS order changes the key unless
   their complete descriptions agree.
2. Rust checks each column against an owned snapshot by OR-reducing
   bitwise XORs. The fold starts at zero. Each step is zero exactly
   when the previous result was zero and the current words agree.
   Induction gives equality of every input word, including the sign
   of zero. There is no numerical tolerance, digest collision or pointer
   identity assumption in the runtime comparison.
3. Assume equal model descriptions imply equivalent reference calculations,
   and assume deterministic, warning-free numerical evaluation for the
   admitted inputs within the current process. Astropy copies coordinates
   into its WCSLIB matrix. The origin adjustment cannot mutate the supplied
   columns. Equal arguments and stable numerical controls then yield the
   saved output bytes. No trigonometric substitution or simplification
   of the FK5 self-transform is used.
4. Astropy can lazily populate a WCS's component descriptions, transform
   graph and the destination equinox's Julian-year format cache. Inspection
   obtains the high-level description. On a hit with cold graph or time
   state, the wrapper also runs the original operation on two positions.
   This assumes those lazy updates are independent of grid length. The
   warmed-state shortcut checks both directions for roundtrips. Tests
   inspect fresh models and mutated parameters. Private caches and all
   possible warning paths have no general equality proof.
5. The result is a new owning NumPy matrix, in interleaved C order.
   Coordinate `i` of axis `k` occupies word `2*i+k`. Reshaping each
   column and broadcasting it back to the original shape reconstructs
   read-only strided views sharing that writable base. The caller can
   mutate the base without changing an earlier result or the stored
   matrix. No result references the input or an evictable Rust buffer.
6. Each entry costs `32*N + key_length` bytes of payload. Column and
   low-level matrix entries have distinct discriminants. Hit promotion
   permutes entries. On insertion, remove least recently used entries
   until the new item fits both limits. Each removal decreases the count
   and charge. A single oversize entry is declined before eviction.
   The scope clears entries on normal and exceptional exit and refuses
   to overwrite a conflicting replacement binding.

## What is verified

[Solver checks](prove.py) establish nonvacuous bit-vector and integer
lemmas for the XOR step, sign, entry separation, array layout, dimension
recovery, field widths and capacity arithmetic. They model the rules.
No Rust or Python compiler, dependency source, FFI boundary or binary
has been formally verified.

[Mixed cache histories](../../../tests/test_wcs_cache_state.py) cover
all 625 four-step traces over four distinct requests and a clear, for
six budgets. Against an independent ordered dictionary they check
membership, output bits, mutation isolation, evictions and byte accounting
after operations. Separate [public tests](../../../tests/test_pixel_mappings.py)
exercise frames, wraparound, CD and PC matrices, edits, layout and ownership,
global and per-instance method changes, malformed calls, exceptions,
fallbacks, context and thread behavior. The optional interpolation test
changes science pixels between passes. [Worker records](REPORT.md)
check complete named observations, subject to SHA-256 collision resistance.

[Boundary checks](qualification.py) create real float64 grids one below,
at and one above each of 8,192 and 16,777,216 positions. They compare
the complete backing matrix digest, view layout and offsets, warnings
and input digests with stock. The observer overwrites the writable
base after each call. The second call must reproduce the original.
The upper tests explicitly raise the budget to 640 MiB to exercise the
row limit. A 4,096 × 4,096 mapping requires slightly more than 512 MiB
and therefore cannot fit the **default** budget. Use a host with several
GiB of available memory for `--large`.

The [script test](../../../tests/test_script.py) registers four FITS
exposures. It checks byte-for-byte output, a three-pixel shift after
editing the pointing, flux changes with fixed geometry and reuse of the
original grid after returning to that pointing.

The contract assumes ordinary installed packages, built-in units, stable
customization registries and numerical libraries, and no external mutation
of inputs, constants, classes or environment during a call. The scope is
synchronous and main-thread only. Module bindings are visible outside the
calling context. Previously imported aliases can bypass acceleration.
An imported wrapper can outlive the block and delegate. Memory exhaustion,
callbacks, invalid raw buffers, concurrent writes, reflexive inspection,
floating-point status flags and all warning registries remain outside
the argument. A same-host observation does not prove identical values on
another CPU, or equivalent performance on a different imaging pipeline.
