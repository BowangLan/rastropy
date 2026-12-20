# Constructing an individual Quantity

[How to use the option](../../quantity-collection.md#creating-individual-measurements) ·
[Python guards](../../../src/rastropy/_quantity_scalar.py) ·
[Rust constructor](../../../rust/src/quantity_scalar.rs) ·
[Differential tests](../../../tests/test_quantity_scalars.py)

## Equivalence claim and assumptions

For the pinned default constructor on an exact accepted scalar and
ordinary unit, the intended result is the same Astropy class, unit
object, dtype, shape, data bytes and view over a fresh writable
zero-dimensional NumPy owner. Independent results must stay independent.
Changing a value through its base must change its view and conversely.
The only intentional additional state is the active scope itself and
its optional diagnostics. Object addresses, introspection of temporarily
replaced descriptors, call frames, error tracebacks, timing, reference
counts and allocation order can differ.

The argument below assumes normal memory availability, ordinary
floating-point settings, a working matching NumPy C API, the unmodified
upstream implementation and no concurrent mutation, injected callbacks
or interpreter instrumentation. The code checks a narrower platform and
version set than the package as a whole. See [the version and source
checks](../../../src/rastropy/_quantity_scalar.py). Arbitrary monkeypatches,
changes to private registry internals or function code in place are
outside this claim. A file hash cannot establish the contents of a live
Python object.

## Argument from the two constructors

1. [Astropy 7.2.4](https://github.com/astropy/astropy/blob/v7.2.4/astropy/units/quantity.py#L412-L571)
   parses an explicit unit first. [Unit](https://github.com/astropy/astropy/blob/v7.2.4/astropy/units/core.py#L2018-L2062)
   returns an existing unit on finding `_physical_type_id`. Reading this
   attribute can have observable effects on a cold cache. For an ordinary
   object with no cached entry, Rastropy therefore calls Astropy. A
   missing or `None` unit selects the original dimensionless default.
2. For a nonempty ASCII alphanumeric name of up to 64 characters
   outside the symbol table, [Generic](https://github.com/astropy/astropy/blob/v7.2.4/astropy/units/format/generic.py#L410-L430)
   returns the live registry entry on a hit. The wrapper checks the
   parser bindings, registry and exact ordinary unit type. It stores
   neither hits nor failures. Aliases requiring parsing, misses, Unicode
   symbols and compound expressions take the upstream parser, including
   its warnings and error notes. Tests change the meaning of the same
   spelling inside nested unit contexts.
3. None of the accepted numbers has its own unit, structured dtype or
   Quantity behavior. For these inputs the default Astropy constructor
   uses `np.array`, casts an integer result to float64, then takes a
   Quantity view. No conversion is needed because the source and target
   unit are identical. For the exact ordinary types
   [`_set_unit`](https://github.com/astropy/astropy/blob/v7.2.4/astropy/units/quantity.py#L817-L842)
   assigns `_unit`.
4. For a Python float or accepted integer, Rust creates a 0-D binary64
   array with [PyArray_New](https://numpy.org/doc/stable/reference/c-api/array.html#c.PyArray_New)
   and initializes the one slot before exposing it to Python. For exact
   NumPy float32, float64, complex64 or complex128, Rust calls
   [PyArray_FromScalar](https://numpy.org/doc/stable/reference/c-api/array.html#c.PyArray_FromScalar)
   with no dtype override. [PyArray_View](https://numpy.org/doc/stable/reference/c-api/array.html#c.PyArray_View)
   invokes the original finalizer and retains the owner. The checked
   class is an actual ndarray subtype. No caller array supplies the
   destination pointer.
5. The scope captures the original constructor, Python-visible policy and
   owner context. An inactive, disabled or foreign invocation delegates.
   On an unsupported call the existing collection hook still sees lists
   and tuples. Other arguments go to the original constructor. A scalar
   hit increments the acceptance count and emits a trace only during
   auditing. Exit restores owned descriptors and preserves conflicting
   replacements.

## What is proved

Run from the repository root with the repository on `PYTHONPATH`.

```sh
study=docs/benchmarks/development379
PYTHONPATH="$PWD" uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
```

[The model](prove.py) checks satisfiable premises and excludes a
counterexample for 61 integer and bit-vector claims. For every nonzero
integer with magnitude at most 2⁵³, normalize the magnitude into a
53-bit significand and choose the exponent from its leading bit.
Reconstruction is exact, including the two signed endpoints. Zero is
exact. Given the documented
[CPython conversion contract](https://docs.python.org/3.12/c-api/long.html#c.PyLong_AsLongLongAndOverflow)
for an integer input, the overflow flag distinguishes an out-of-range
sentinel from a genuine −1. The byte lemmas model the eight-byte store
and component positions. These statements assume the specified
conversion, layout and buffer contracts. The solver does not execute the
compiler, the C API, the cache policy, NumPy’s scalar copying or Astropy.

## What was tested

On Linux x86-64, CPython 3.12.16, NumPy 2.5.5 and Astropy 7.2.4, the
[installed unit tests](upstream.py) gave 3,823 passes, 23 skips and
3 expected failures in each mode. Setup, call and teardown records
agreed after sorting by test ID and phase. SHA-256 of the normalized
records was `15f2ddfeb3e73035973c3f553cc38ab6c077a3ddad0820a94a0b3f26f53fe529`.
The scalar option served 3,321 numeric calls and 26 calls with a unit
name in Rust. The counts include test setup. Skips and expected failures
provide no evidence of correct results on those inputs.

```sh
uv sync --locked --python 3.12.16
export PYTHONPATH="$PWD/src:$PWD" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
uv run --locked --no-sync python -B -m pytest -q tests/test_quantity_scalars.py tests/test_native_buffers.py
out=$(mktemp -d)
for arm in stock prior current; do
    uv run --locked --no-sync python -Bs docs/benchmarks/development379/upstream.py "$arm" "$out/$arm.json"
done
cmp "$out/stock.json" "$out/prior.json"
cmp "$out/stock.json" "$out/current.json"
```

The differential suite covers 8,192 random NumPy scalar payloads,
explicit NaN payloads, infinities, subnormals, signed zeros, integer
boundaries, unit identity, warnings, failure classes and messages,
array ownership, pickle and metadata, context and thread changes,
descriptor conflicts and stale aliases. The [buffer tests](../../../tests/test_native_buffers.py)
cover unaligned and read-only inputs. This is empirical validation.
There is no general proof of all Python behaviors, ABI safety on other
builds, or equality under allocation failure or asynchronous exceptions.
