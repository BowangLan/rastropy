# Geometry compatibility and proof obligations

The reference is Astropy 7.2.4 with NumPy 2.5.5 and pyerfa 2.0.1.5.
Use the [public scope and domain](../../solar-geometry.md) with valid
Astropy objects and ordinary numeric storage. The
[adapter](../../../src/rastropy/_geometry.py) checks eligibility before
calling the [Rust kernels](../../../rust/src/geometry.rs). The
[earlier analysis](../development229/PROOF.md) covers the original
single-vector conversions, rotation and single-turn wrap.

## Integer results proved for the model

[prove.py](prove.py) asks Z3 to find a witness for each set of
premises and then to refute each of twelve conclusions. A timeout or
unknown answer fails the check. The variables are mathematical integers.

* Appending a row-major dimension of length m maps indices i and j to
  i m + j. The bounds, uniqueness, transition and byte-offset identities
  apply inductively to vectors, images and cubes. The last step is 8
  bytes for contiguous values or 24 for a component of interleaved xyz.
  For n ≤ 2²⁶, an xyz array spans at most 1,610,612,736 bytes. A component
  beginning at byte 8 k, 0 ≤ k < 3, fits that span. Distinct disjoint
  half-open spans cannot contain a common byte. Input views can alias
  one another. No output can overlap an input or another output.
* Let k be one or the worker count after all limits, with 2 ≤ k ≤ 8
  implying n ≥ 65,536 k. With w = ceil(n / k), there are k nonempty
  chunks. Only the last can be short. A local element j of chunk i
  maps to row i w + j, within bounds, before the next chunk, with the
  same flattened offset for scalar and triple outputs. Conversely, write
  any row as a Euclidean quotient and remainder modulo w. The quotient
  and remainder index a legal chunk and a valid row in that chunk.

These facts are conditional on the implementation computing those
dimensions, spans and chunk lengths. The model assumes valid, live
buffers, address ranges representable without pointer overflow and the
documented NumPy and Rust slice semantics. It does not verify the
compiler, threading runtime, Python interpreter or source code.

## Argument by inspection

* The caller keeps the GIL and the NumPy borrows. Scoped Rust threads
  can only read the source views and write their own mutable slices.
  The first chunk runs on the caller. No worker calls Python. Scoped
  threads finish before the function returns. If a worker declines or
  creation fails, the adapter discards the private result and invokes
  Astropy. No partial output reaches the public caller. The private
  buffer interface does not promise rollback. In-place longitude wrapping
  stays serial and completes its rejection scan before any mutation.
* Every row uses the same formulas independent of the partition.
  For a = (x,y,z), b = (u,v,w), the dot product is (xu + yv) + zw.
  Rotation starts its accumulation with positive zero. That difference
  matters for signed zeros. The norm takes the square root of
  (xx + yy) + zz. The cross product computes yw − zv, zu − xw and
  xv − yu separately. No multiply-add contraction is intended. Magnitudes
  ≤ 2⁴⁰⁰ keep the sums of at most three finite products below 2⁸⁰².
  This argument permits subnormal values, rounding and cancellation.
  Each row admits at most one quiet NaN encoding. Propagation of that
  encoding and transcendental functions still depend on the platform.
* For separate components, eliminating intermediate stacks requires
  plain state, matching shape and unit identity within each vector.
  Cached xyz data could differ from components, so the product path
  declines it. Inverse conversion reads eligible packed caches directly.
  Outputs start as shaped allocations with flat native views. Astropy
  handles the result unit, subclass and constructor, including the
  copied packed cache for a cross product. Reference methods retain
  responsibility for unsupported broadcasts, conversion hooks and
  differential errors. The scope restores only its own bindings.

## Empirical observations

The [differential suite](../../../tests/test_geometry_conversion.py)
compares bytes, dtypes, shapes, strides, flags, bases, units, component
aliasing, cache state, input preservation, warning classes and messages
and selected exception types and messages. Tests require the intended
dispatch. Cases include the 4,096 threshold, late rejection across chunk
boundaries, packed, transposed and reversed inputs, read-only sources,
alternate units, NaN payloads, signed zeros, subnormals, cancellation,
a conversion exception with its cause, and interruption after another
caller changes a binding. Rust tests exercise a separate child thread
and a late decline. The maximum length is modeled, not exhaustively
allocated for every operation.

The seeded cube check uses NumPy default_rng seed 2792027 and compares
24 pairs of 17 × 89 × 137 interleaved cubes, or 4,974,744 vector pairs.
It scales random values by powers of two with exponents from −1074
through 400. It also inserts reversed components, opposite vectors,
signed zeros and matching quiet NaN payloads per affected row. Each
of eight unit combinations occurs with each pattern. The three
operations run with requested worker limits of one and three. These
limits do not guarantee available CPU capacity. To replay just this
check, use

```sh
uv run --locked --no-sync python -m pytest -q tests/test_geometry_conversion.py::test_seeded_product_cubes
```

[upstream.py](upstream.py) runs eight installed Astropy suites with
network access disabled and compares source hashes, test identifiers,
phase outcomes, skips, deselection and ordered warning records across
two interpreters. The [local summary](upstream.json) records 632 passes,
34 warnings and no skips per process. All observed calls delegated to
Astropy. This checks interaction with existing code. Direct native
evidence comes from the differential tests and the separate
[SunPy experiment](METHOD.md). Its statement checkpoints capture
selected state, not every possible side effect.

## Unresolved obligations

Arithmetic assumes IEEE binary64, nearest rounding, gradual underflow,
masked exceptions and compatible platform math routines. Linux x86-64
workers and the calling thread check the floating-point controls for
conversion, rotation and products. Other builds run serially and
wrapping relies on the caller's environment. Bitwise equivalence for all
libm functions, NaN encodings and unit combinations remains unproved.
There is no claim for out-of-memory behavior, invalid buffer exporters,
concurrent writers, arbitrary monkeypatches, exact tracebacks, reflection,
timing of signals, hardware status flags or scheduler interleavings.
OS thread creation failure has a fallback by inspection. It has not been
injected into the public Python test process.

## Repeat the checks

From the repository root after the release build described in the
[project README](../../../README.md), run

```sh
study=docs/benchmarks/development279
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python "$study/prove.py"
PYTHONPATH="$PWD" uv run --locked --no-sync python -B "$study/upstream.py"
uv run --locked --no-sync python -m pytest -q tests/test_geometry*.py tests/test_native_buffers.py
cargo test --locked geometry
```
