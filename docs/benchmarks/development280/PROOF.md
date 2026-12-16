# Equivalence of the radiation-free flat model constructor

## Scope

[Astropy's FlatLambdaCDM](https://docs.astropy.org/en/stable/api/astropy.cosmology.FlatLambdaCDM.html)
supports many more calls than the accelerated path. The reference for
this experiment is [Astropy 7.2.4](https://github.com/astropy/astropy/blob/v7.2.4/astropy/cosmology/_src/flrw/lambdacdm.py).
The checks cover NumPy 2.4.6 and 2.5.5 in the tested environments.

The [adapter](../../../src/rastropy/_flat_models.py) temporarily replaces
`FlatLambdaCDM.__init__` in an owning main-thread context. It accepts
new, empty instances of this exact class. Supply H0 and Om0 positionally
or by keyword, without optional arguments, in ordinary Python floats,
integers or NumPy float64 scalars. The inclusive numeric ranges are
[1, 200] in km/s/Mpc and [0, 2], respectively. The limits are dispatch
choices. They do not restrict Astropy's scientific domain.

The first eligible construction runs through Astropy. Check the kernel's
density and dark energy against it, the CGS units, Hubble unit identity
and the scalar function selected by Astropy. A mismatch leaves the
scope on the reference path. Subsequent eligible calls use Rust only
while the guards hold. The check does not establish all other models
by induction. No model or result quantity is reused.

## Ten solver checks

[prove.py](prove.py) asks for a satisfying input and then checks that
the negated conclusion is unsatisfiable. Unknown or timeout fails.
The floating-point claims use binary64 with nearest-even rounding.
The range claims use real numbers and a rational rounding enclosure.

1. For finite nonnegative matter density through 2 with sign bit zero, adding positive zero preserves the bit pattern.
   Repeating the identity covers the three zero terms. For negative zero
   the sum changes sign, but subtracting either zero from one gives the
   same result. At exactly one, subtraction returns positive zero. These
   three bit-level checks justify simplifying the flatness adjustment.
2. Assuming normal binary64 operations at the stated constants, each of
   the four exact values before rounding is well inside the normal range.
   At each step the next precondition allows relative error up to 2⁻⁵²
   from all earlier rounded operations. The final density is strictly
   between 10⁻³³ and 10⁻²⁷ g/cm³. These five range checks exclude zeros,
   overflow and underflow in this calculation.
3. The eight-bit integer magnitude guard is inside the exact binary64
   integer range. The separate survey check shows that each positive
   integer weight prefix increases within that exact range, given the
   verified total of 882,889. The latter is a benchmark property.

These are proofs of the stated formulas and bounds. There is no
formal translation of the Python, PyO3 or Rust implementation.

## Remaining argument by inspection

The [Rust calculation](../../../rust/src/flat_model.rs) evaluates
`((3 * (h * h)) / ((8 * π) * G)) * scale` in the same order as
[FLRW.critical_density0](https://github.com/astropy/astropy/blob/v7.2.4/astropy/cosmology/_src/flrw/base.py).
The measured binary64 constants for 8πG and the factor from the CGS
unit search are `0x1.cd16f66b0c0c4p-30` and `0x1.76bf41375a757p-140`.
In particular, combining division and multiplication into a single
coefficient would need a different rounding argument. Matching requires
the reference scalar power by two to round as one multiplication and
the compiler to preserve operation order. Tests exercise those assumptions.

With the default CMB temperature zero, both present-day photon and
neutrino density fractions are positive zero. Flatness fixes curvature
at zero. Astropy still chooses its own optimized age, lookback and
distance methods, including the special de Sitter and Einstein-de Sitter
branches. The scalar callback and its argument tuple refer to the
current model's values. The adapter creates fresh metadata, Hubble,
temperature and critical-density quantities, CGS composite unit and
neutrino information. Reference Hubble and temperature read-only flags,
array bases, mutable density storage and attribute insertion order are
observable. The nominal unit definitions are shared.

The native namespace check compares ordered identities of keys and
values in the CGS module against a retained shallow snapshot. It does
not invoke equality on the objects. The adapter checks base membership,
version, selected bindings, parameters, unit configuration and NumPy
error settings. Reinitialization, subclasses, quantities as inputs,
changed optional parameters, incompatible controls and rejected scalar
values use the saved original method. Errors may mutate a partially
initialized object, so the original method runs before any speculative
field writes on those calls. Exit restores only the binding installed
by this scope. Nested scopes do not install a second wrapper.

## Differential evidence

The [constructor tests](../../../tests/test_flat_models.py) compare
fresh and evaluated state, exact scalar and array bytes, units, strides,
flags, aliases, mutable data independence and owners of methods. They
check boundaries, singular models, NaNs, failures and warning sequences,
pickle round trips, cloning and partial state after a second initialization.
The clone of an unnamed model with changes raises TypeError on this
reference. Pickle can reconstruct a distinct unit object. The tests compare
the same stages in both arms. Other cases cover foreign threads, a copied
context, exceptions, replaced bindings, altered registries and backend
controls. [Native argument tests](../../../tests/test_native_buffers.py)
reject vectors in all four scalar or dictionary positions.

[domain.py](domain.py) adds 3,229 scalar comparisons on each NumPy
version. It exercises both zeros and the powers of two from 2⁻¹⁰⁷⁴
to 2 with adjacent values inside the interval. H0 cycles through
all eligible integers and neighbors of the exponent boundaries and
upper limit. Every candidate after the initial model must reach Rust.
Each pair uses the saved Astropy initializer and the scoped constructor
in the same process. The observations include scalar bits, units, array
flags, selected methods, aliases, representation and warnings.

A separate arithmetic check uses the vector form of Astropy's
critical-density expression with quantities. It tries eight seeded
suffixes per 16-bit fraction prefix per eligible H0 exponent and
keeps the in-range values. All 3,964,928 results matched the Rust
kernel by bytes in each environment. This check passes empty namespace
dictionaries and covers only numerical arithmetic. The two runs used
the same inputs and produced matching [digests](domain.jsonl) on
NumPy 2.4.6 and 2.5.5. These are finite samples of the domain.

[upstream.py](upstream.py) compares eight installed Astropy suites
in four fresh interpreters. One pair starts cold. In the other pair both
sides first construct a plain model and exclude that call from dispatch
counts. Compare source hashes, per-test phase outcomes, skip and expected
failure reasons, warnings, deselection, registry entries and identities
of surviving classes. The first exploratory check incorrectly assumed
the suite would leave the registry unchanged even in stock Astropy.
Stock registers six additional test classes. The corrected check compares
the whole ordered transition and still requires exact method restoration.

The [local summary](upstream.json) records 1,312 passes, 47 skips and
16 expected failures in each process. The [public Python 3.12 job](https://github.com/BowangLan/rastropy/actions/runs/49717930083/job/153154129771)
recorded 1,310 passes, 49 skips and 16 expected failures per process.
It lacked pandas for two additional tests of FLRW. The scoped and
stock outcomes matched within each environment.
All 200 observed constructor calls
used Astropy on the cold run. Only one used Rust on the warm run. The
other 199 delegated. Most evidence for native execution comes from the
differential suite and the [actual analyses](METHOD.md).

## Unresolved obligations

Assume the pinned units, constants and installed implementations are
unmodified, ordinary valid objects, stable registry contents during
each call, no concurrent mutation and normal binary64 arithmetic.
Linux x86-64 checks the floating-point controls. Other platforms rely
on the caller. The snapshot cannot rule out all in-place changes to unit
internals, validator code, overridden descriptors or other arbitrary
monkeypatches. Reflection on the temporary wrapper, allocation failures,
exact traceback frames, GC timing, signals, hardware flags, warnings'
source locations and side effects of arbitrary hooks are outside the
claim. Numerical and serialization observations remain empirical beyond
the solver checks above.

## Reproduce

```sh
study=docs/benchmarks/development280
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python "$study/prove.py"
uv run --locked --no-sync python -m pytest -q tests/test_flat_models.py tests/test_native_buffers.py
uv run --locked --no-sync python -B "$study/domain.py"
PYTHONPATH="$PWD" uv run --locked --no-sync python -B "$study/upstream.py"
PYTHONPATH="$PWD" uv run --locked --no-sync python -B -S "$study/chain_check.py" chain.1.txt | cmp - "$study/chain-science.json"
cargo test --locked flat_model
```
