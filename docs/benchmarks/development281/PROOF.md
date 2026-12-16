# Equivalence of the distance calculations

The two public scopes have different reference implementations.
[Hubble scales](../../../src/rastropy/_hubble_scales.py) compare to
[Astropy's HubbleParameter](https://docs.astropy.org/en/stable/api/astropy.cosmology.traits.HubbleParameter.html).
[Scalar angular distances](../../../src/rastropy/_lensing_distances.py)
compare to the two angular diameter methods in lenstronomy 1.14.0
using SciPy's linear interpolator. The latter is an optional
downstream integration. See [the API guide](../../cosmology.md#lazy-hubble-quantities)
for usage and [the protocol](METHOD.md) for the workflow checks.

## Assumptions

* Astropy 7.2.4 with default constants, ordinary valid model objects
  and unmodified units, classes and underlying implementations. The
  Hubble tests cover NumPy 2.4.6 and 2.5.5. The lensing adapter checks
  those versions paired with SciPy 1.17.1 and 1.18.1 respectively and
  a pinned source digest. The measured application uses 2.4.6 and
  1.17.1. Admission of another environment is not evidence for it.
* Standard binary64 nearest-even arithmetic with gradual underflow,
  separate operations in source order and no contraction. The Rust
  calls check the floating-point control mode on Linux x86-64. Other
  platforms rely on the caller. Assume conventional, correctly aligned,
  live array storage. No concurrent mutation or concurrent use of the
  class bindings. Use the main thread.
* Checks cover specific attributes and NumPy error settings. A change
  to an unobserved private cache, internal unit definition, function
  body or arbitrary dynamic hook can violate these assumptions.
  Reflection on temporary bindings, exact traceback frames, warning
  line numbers, hardware exception flags, GC order, signals and
  allocation failures are outside the claim.

## Eleven solver checks

[prove.py](prove.py) checks satisfiability of each set of assumptions
then demands unsatisfiability of the negated conclusion. Both unknown
and timeout fail. The [kernel](../../../rust/src/distance_scales.rs)
uses Rust's partition point on an increasing grid.

1. Assume the partition contract and a finite query in the closed grid
   range. The prefix of knots less than or equal to the query is
   nonempty. The index immediately before the partition is valid.
2. A partition at the end implies equality with the last knot.
3. Off a knot, both adjacent indices are valid and strictly bracket
   the query. The count limit of 4,096 keeps those index operations
   inside Rust's supported index range.
4. A strict adjacent order makes membership in the prefix propagate
   to the previous knot.
5. A binary64 adjacent difference rounded to at least 10⁻¹⁰ implies
   strict ordering for finite knots in [0, 12].
6. The angular diameter divisor 1 + z is in [1, 13] over the real
   interval. Rounding at these bounded positive endpoints stays safe.
7. Three real bounds put the exact quotients H0/100, c/H0 and 1/H0
   strictly inside (10⁻⁴, 10⁹) for H0 in [1, 200]. Two more checks
   put the products after the distance and time conversions inside
   the same range. These allow relative error up to 2⁻⁵² in each
   preceding quotient and use the exact rational representations of
   the binary64 conversion factors.

The proofs establish these local claims given their premises. They
do not translate the Python or Rust implementations or verify SciPy,
NumPy, PyO3, the compiler or the partition point implementation.

## Remaining argument and state

### Hubble quantities

Only the ten exact FLRW classes listed in the adapter are eligible.
The H0 parameter must be an ordinary read-only scalar float64 quantity
in the reference unit with the expected attributes. Registry and
binding checks guard access. The first eligible read of each property
in a scope runs the original function and checks the type, unit and
value before enabling that path. Each subsequent miss recomputes from
the current model. The descriptor caches just the requested value.
Pre-existing cached values bypass the descriptor, including modified
quantities. Deleting a cached entry enables a new computation.

[Astropy's unit arithmetic](https://github.com/astropy/astropy/blob/v7.2.4/astropy/cosmology/_src/traits/hubble.py)
divides before converting to Mpc or Gyr. Rust therefore uses
`(299792458.0 / H0) * 0.001` and
`(1.0 / H0) * 977.7922216807891`. Moving the conversion before division
changed 238,628 distance and 128,046 time results in the seeded test.
New mutable quantities have independent array storage and the standard
named unit. The dimensionless value is a NumPy float64. The
[tests](../../../tests/test_hubble_scales.py) compare all property orders,
object identity on reaccess, mutations, radiation and curvature, failed
conversions, warning sequences, context and exception handling, and
replacement of a binding during scope exit. Pickling can rebuild a
distinct unit. Both arms compare their deserialized states to each other.

### Angular distances

Guard the method bindings, zero curvature, selected
[linear interpolation method](https://github.com/scipy/scipy/blob/v1.17.1/scipy/interpolate/_interpolate.py)
and array storage. The original uses
[NumPy interpolation](https://github.com/numpy/numpy/blob/v2.4.6/numpy/_core/src/multiarray/compiled_base.c).
Read the current knots and ordinates on every call, including edits
made since constructing the interpolator. Require in-range scalar
queries, 2 to 4,096 knots from zero through at most 12, gaps of at
least 10⁻¹⁰ and finite ordinates in [0, 10⁹]. An exact knot returns
its stored bits. Otherwise evaluate the segment slope, multiply by
the offset from the left knot and add its ordinate. This range bounds
the slope magnitude by about 10¹⁹, far below overflow. Subnormal
intermediates can occur. Agreement there remains empirical.

For a zero lower redshift the original skips the first lookup. This
can matter for signed zero. Otherwise subtract the lower comoving
distance, including for reversed pairs. Divide by one plus the upper
redshift and return a fresh Astropy Mpc quantity. Unsupported arguments
go to the original method with their original call syntax. In particular,
the adapter leaves out-of-bounds failures to SciPy. The
[tests](../../../tests/test_lensing_distances.py) compare raw results,
units, dtype, array flags, storage, warnings, exceptions, altered grids,
foreign contexts and restoration. The public scopes only restore
bindings they still own.

## Empirical checks

[domain.py](domain.py) compares 495,641 H0 values to Astropy Quantity
arithmetic, using all admitted 16-bit fraction prefixes at each eligible
exponent with seeded low bits, plus endpoints and adjacent numbers.
It compares 96,372 angular queries to an unmodified SciPy interpolator
on eight grid sizes and three ordinate patterns. The
[recorded digests](domain.jsonl) agree on both numerical profiles.
These are arithmetic checks, separate from full Python calls.

[lensing_tests.py](lensing_tests.py) runs the installed interpolation
tests in isolated processes. All three passed with identical phase
outcomes and two deprecation warnings. An initial routing expectation
assumed native single-redshift calls. Inspection showed that all six
use array arguments or curved models. The [corrected record](lensing-tests.json)
checks six delegations, one native pair, two delegated pairs, eight
native Hubble distances and three native grids.

[upstream.py](upstream.py) compares all 33 installed Astropy cosmology
test modules in fresh processes. Both stock and candidate perform the
same warm-up when selected. Compare ordered registry transitions,
surviving class identities, warnings, test phases, exclusions, skip
and expected-failure reasons. Check restoration of the original
descriptors and class namespace after the scope.

The [local run](upstream.json) recorded 5,742 passes, 314 skips and
108 expected failures in all four processes. Cold and warmed outcomes
had matching digests. The registry grew from 11 to 19 classes in each
run. Rust handled 156 property misses in the cold run and 155 after
warm-up. Cached accesses bypass dispatch. No general proof of Python
object equivalence follows from these finite tests.

The [hosted Python 3.12 run](https://github.com/BowangLan/rastropy/actions/runs/49738027189/job/153219738761)
recorded 5,731 passes, 325 skips and 108 expected failures per process.
The runner skipped eleven additional tests requiring pandas. Outcome
comparisons pair processes within the same environment. Even with
matching dependency versions, the [notebook replays](README.md#reproducibility-across-machines)
show why exact cross-host reproducibility remains an open question.

## Reproduce

Run from the root project with its locked dependencies installed.
The second group uses the optional consumer and the built extension.

```sh
study=docs/benchmarks/development281
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python "$study/prove.py"
uv run --locked --no-sync python -B "$study/domain.py"
PYTHONPATH="$PWD" uv run --locked --no-sync python -B "$study/upstream.py"
cargo test --locked distance_scales

consumer=docs/benchmarks/development275/consumer
uv sync --locked --project "$consumer" --python 3.12
export PYTHONPATH="$PWD/src:$PWD"
py="$consumer/.venv/bin/python"
"$py" -B -m pytest -q tests/test_hubble_scales.py tests/test_lensing_distances.py
"$py" -B "$study/lensing_tests.py"
"$py" -B "$study/domain.py"
"$py" -B "$study/recompute.py" chain.1.txt sdss-dr7qso.dat.gz | cmp - "$study/science.json"
```
