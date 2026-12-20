# Which part of proper motion runs in Rust?

Use [the same SkyCoord call](../../coordinates.md#stellar-proper-motion)
on fresh coordinates. The [scope](../../../src/rastropy/coordinates/_space_motion.py)
replaces one representation change during synchronous calls. The
[Rust kernel](../../../rust/src/space_motion.rs) computes the intermediate
coordinates needed by [Astropy's apply_space_motion](https://github.com/astropy/astropy/blob/v7.2.4/astropy/coordinates/sky_coordinate.py#L625-L707).
Astropy still converts epochs to TDB, calls ERFA `pmsafe`, constructs
the new coordinates and handles frames, caches and warnings. The
[documentation](https://docs.astropy.org/en/stable/coordinates/apply_space_motion.html)
explains the physical assumptions of that propagation.

| Event in `capture_dispatch()` | Original operation | Work in Rust |
|---|---|---|
| `position and rates` | `UnitSphericalRepresentation.represent_as(SphericalRepresentation, SphericalDifferential)` | Spherical position, longitude rate with the cos(dec) factor removed, latitude rate and radial residual |
| `position` | Same representation call targeting `SphericalCosLatDifferential` on post-propagation radian positions | Only the position. The original differential conversion retains the velocities and any aliases. |

The representation stays in the normal Astropy frame cache. A repeated
epoch call on that frame can skip the first conversion. A subsequent read
of `.ra` or `.dec` can add a conversion of its own. A hit on one
conversion implies nothing about the next one.

## Domain

* Use an exclusive synchronous scope on the main thread with ordinary
  Astropy classes, methods and registry. Qualification checks CPython
  3.12, little-endian Linux x86-64, Astropy 7.2.4, NumPy 2.5.5, PyERFA
  2.0.1.5 with ERFA 2.0.1, three representation source hashes, key live
  bindings, unit converters, standard NumPy error handling and the
  floating-point environment. The first candidate runs a 257-row
  bitwise check in both degree and radian input units.
* Two positional target classes, exact unit-spherical input and a single
  `"s"` differential. All component arrays have 1,024 to 16,777,216
  rows with native aligned contiguous binary64 storage. No masks, custom
  fields or column metadata. Input buffers may be read-only or aliased.
  Before propagation the two rate fields use plain `mas / yr`, on a
  `UnitSphericalCosLatDifferential`. The position-only path accepts
  `SphericalDifferential` and `SphericalCosLatDifferential`.
* Input longitude is in [0, 360) degrees or [0, 2π) radians with the
  default wrap angle. Latitude has absolute value at most 89.99°
  or its binary64 radian equivalent. Both angles use the same unit.
  Rates sent to Rust have magnitude at most 1,000,000 mas/yr. Each value
  read by the kernel is finite and zero or at least 2⁻⁴⁸ in absolute value
  in its input unit. A single rejected element declines the entire call.
* Unsuitable calls go through Astropy, including its own validation
  and any mutation of noncanonical wrapped values. This covers small
  arrays, six-dimensional source coordinates, poles, negative longitudes
  stored in a modified raw view, incompatible units, malformed bindings
  and unsupported builds. The disabled backend and nested scopes retain
  the existing behavior. The outer scope restores the class method when
  it still owns that binding. This is a temporary process-wide hook.

## What follows mathematically?

Let s and c denote the sine and cosine of longitude, and m and n the
sine and cosine of latitude. In real arithmetic, east E = (−s,c,0),
north N = (−mc,−ms,n) and radial R = (nc,ns,m) form an orthonormal
basis. The input tangential velocity v = p E + q N therefore has
projections (v·E / n, v·N, v·R) = (p/n, q, 0) away from a pole.

Those simplified expressions lose bits for actual floating-point
data. The kernel computes the components of v first, divides the
longitude basis by n **before** the dot product, groups the first
two terms in each sum and keeps the rounded radial residual. It
computes the position from the Cartesian vector via the same polar
formula as ERFA. Both the distance and the angles can change in their
last bits. Reusing the input angles, setting distance to one or forcing
the radial residual to zero would miss observable values.

[prove.py](prove.py) checks twelve conditional statements with Z3,
with a satisfiable premise and an unsatisfiable negated conclusion for
each. Six concern the real basis, inverse and bounds, two concern
binary64 zero and multiplication identities under round-to-nearest,
and four concern indices, address bounds, independent stores and
discarding partial results. For the bounds we assume cos(dec) ≥ 0.0001.
The memory model assumes disjoint fresh result owners, valid borrows
and publication only after a successful fill. The bindings borrow the
sources under the GIL and allocate separate NumPy arrays. The model
does not verify the compiler, Rust, PyO3, libm, unit registry or the
purity and equivalence of each trigonometric operation.

## What was checked empirically?

* [Focused cases](../../../tests/test_space_motion.py) compare component
  bytes (including negative zero), units, array owner chains and flags,
  input state, aliases, frame caches before and after access, time tags,
  warnings, exception types and messages. They exercise cold imports,
  repeated calls, durations, vector epochs, invalid arguments, guard
  failures, escaping methods and restoration on exceptional exit.
  [Native buffer checks](../../../tests/test_native_buffers.py) inject
  misalignment into each input separately.
* [screen.py](screen.py) checks 50 batches covering 2,007,050 directions
  and 12,042,300 output words. It includes neighbors of the quadrants,
  signed zeros, rate exponents, shared inputs, frozen inputs, mixed
  lengths and protocol 5 pickle bytes at smaller sizes. All cases
  require an audited Rust rate conversion. On the development machine
  the concatenated result digest was
  `4c54b3633814f4c622edad59bf9450b6e72d49cac4cf19d449efadacbe1855e4`.
* [upstream.py](upstream.py) compared outcomes across ten installed
  Astropy coordinate suites. Each arm returned 932 passes, six expected
  failures and two deselections. There were 24 recorded declines in
  the scoped run. These cases check compatibility with the hook present.
  They provide no coverage of the Rust branch.

Warnings are compared by category, message and order. Traceback line
numbers, warning stack locations, private unit caches, allocator and
timing behavior are outside the contract. The evidence cannot guarantee
universal bitwise agreement across math libraries or processors.
Recheck a different platform. Exclude untrusted object internals,
arbitrary monkeypatches, concurrent calls or mutation, signals during
publication and allocation failure. The scope does not independently
establish the scientific suitability of linear space motion or of
omitting distance and radial velocity.

## Reproduce from the repository root

```bash
uv sync --locked --python 3.12.16 --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
export PYTHONPATH="$PWD/src:$PWD" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
study=docs/benchmarks/development365
uv run --no-sync python -B -m pytest -q -W error tests/test_space_motion.py tests/test_native_buffers.py
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --no-sync python -B "$study/screen.py"
out=$(mktemp -d)
for arm in stock scope; do
  uv run --no-sync python -B "$study/upstream.py" "$arm" "$out/$arm.json"
done
cmp "$out/stock.json" "$out/scope.json"
```
