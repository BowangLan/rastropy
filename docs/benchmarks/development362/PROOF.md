# Horizontal table stacking

[Usage](../../table.md#stacking-tables) ·
[Python admission](../../../src/rastropy/table/_horizontal.py) ·
[Rust layout and copy](../../../rust/src/hstack.rs) ·
[Tests](../../../tests/test_hstack.py) ·
[Example on Legacy Surveys DR9](../../../examples/legacy_photoz.py)

## Scope

The [public Astropy function](https://docs.astropy.org/en/stable/api/astropy.table.hstack.html)
places tables **side by side in row order**. Equal lengths alone cannot
establish that two records concern the same source. Verify object IDs before
stacking or use a keyed join. The [DR9 example](../../../examples/legacy_photoz.py)
compares all three components of the ID and raises if any row differs.

Use `rastropy.table.hstack`, its `rastropy.table.operations` alias,
or the reversible `rastropy.accelerate_hstack()` block around existing
Astropy imports. The block installs a wrapper at the private `_hstack`
lookup. The original [Astropy 7.2.4 code](https://github.com/astropy/astropy/blob/v7.2.4/astropy/table/operations.py)
still checks the public arguments, normalizes inputs, returns a singleton
unchanged, and merges table metadata after assembly. It can still warn
or raise after the Rust step. The scope checks the calling code, owning
context, main thread and selected bindings before admitting a call.
Restoration leaves a replacement installed by another caller intact.

The current path requires the following conditions after normalization.

* CPython 3.12, little endian, Astropy 7.2.4, NumPy 2.5.5, the native
  extension and an enabled backend. The measured hosts use 64-bit Linux.
* Two to 512 tables of the same exact Table or QTable class from Astropy
  or Rastropy. All must be unmasked, with 2 through 16,777,216 rows
  each and the same length. All three join types give the same row set
  under this condition. A table needs at least one column.
* At most 4,096 fields and 2 GiB of packed data in total. The default
  duplicate-name pattern applies. Input column names are nonempty plain
  strings. Explicit table labels form a plain list or tuple of the right
  length. Each input string is at most 256 UTF-8 bytes. Unpaired surrogates
  or collisions after renaming go back to the original function.
* Exact, unindexed Column objects. Numeric, boolean or fixed-width text
  storage, dtype character in `?bBhHiIlLqQefdFDSU`, either byte order,
  no dtype metadata. Scalars per row or a contiguous vector of elements
  per row occupy 1–256 bytes. A positive row stride between the field
  width and 65,536 bytes allows gaps, as in FITS records. Read-only and
  unaligned inputs qualify.
* Ordinary column state, empty info attributes, string or absent description
  and display format, and plain bounded metadata. Nested dictionaries,
  lists and tuples of elementary values can qualify. The guard limits each
  tree to depth 16 and 4,096 visits. For Table columns we accept standard
  Unit, IrreducibleUnit, PrefixUnit, CompositeUnit, UnrecognizedUnit and
  the regular function unit class of `u.mag` with an initialized physical
  type identifier. QTable quantity columns are mixins and delegate.

The original routine handles row padding and truncation, masks, indices,
mixins, subclasses, custom formats, arbitrary metadata hooks, changed
bindings and inputs outside these limits. The accelerated path does not
convert a unit, sort a column or calculate a new numeric value.

## Why each step is needed

1. Astropy checks name collisions before asking for the table lengths.
   Rust records which names occur in several tables, adds the table
   label to **every** occurrence of each shared name, and rejects a
   repeated output. On rejection the wrapper calls Astropy before it
   creates a length cache or touches lazy column metadata. This preserves
   the original exception and error precedence.
2. Accepted inputs have no missing rows. The reference slices a column
   and inserts a copy. Rust copies the bytes directly into separate new
   NumPy allocations in original order. Dense fields use a single copy.
   For interleaved rows it visits up to 64 rows at a time across columns.
   Read spans can overlap each other. Before the first write it verifies
   every shape, stride, bound, borrow and destination span and checks
   that no write overlaps any other read or write. The GIL and array
   borrow guards stay held throughout the copy.
3. Public objects still need Astropy state. The wrapper initializes
   source lengths, constructs a real table, builds Column views of
   independent owning arrays, transfers unit identity and display state,
   deep-copies nonempty metadata through the descriptor and initializes
   lazy metadata on a sliced input. Astropy links the columns to the
   result. Reading its length recreates the cache established during
   the second insertion. Public metadata merging runs last.

## Which claims are proved?

The [solver script](prove.py) checks satisfiable premises and requires
the negation of each of 15 claims to be unsatisfiable. It covers the
shared-name recurrence, insertion of a fresh name, overlap detection
by two running end offsets, ordered and disjoint byte writes, source
bounds, dense-copy offsets, the induction step for equality of a copied
prefix and unique coverage by 64-row tiles. The sweep assumes sorted
nonempty half-open intervals. The write-size model assumes valid buffers
and matching byte widths. The empty prefix is equal by definition.

These arithmetic and set lemmas do not verify the bindings, the NumPy
memory model, actual Rust compilation, the allocator, Unicode formatting,
the behavior of Astropy descriptors or the full reference implementation.

```sh
PYTHONPATH=. uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python docs/benchmarks/development362/prove.py
```

## Differential evidence

[Dedicated cases](../../../tests/test_hstack.py) compare raw bytes,
layout, flags and ownership, pickle bytes on eligible tables, mutations,
weak parents, metadata links, cache state, warning categories and text,
failures, disabled and nested scopes, stale aliases and other threads.
They include edge rows around each tile, two numeric byte orders, NaN
payloads, noncanonical bool bytes, fixed strings, lazy slices, overlapping
inputs, naming conflicts and malformed final buffers. Generated name
sets check Rust against Astropy's map. [Example tests](../../../tests/test_legacy_photoz.py)
exercise a shifted final ID, mismatched counts, an exact threshold,
missing values and FITS unit preservation.

The installed tests ran in separate processes on the pinned stack.
The sequence of test names, phases, outcomes and expected-failure flags
agreed between stock and scoped calls.

| Installed modules | Passed per arm | Other outcomes | Rust stacks | Delegated stacks |
| --- | ---: | --- | ---: | ---: |
| Astropy operations, column, mixin, table and table initialization | 1,327 | 5 skips, 14 expected failures, 2 remote cases deselected | 19 | 79 |
| Photutils 3.1.1 PSF components, photometry and iterative fitting | 216 | None | 164 | 104 |

[Photutils](https://github.com/astropy/photutils/blob/3.1.1/photutils/psf/_components.py#L1288-L1294)
stacks fitted values and uncertainties. These are calls during tests,
not timed PSF fits or estimates of workflow frequency.

```sh
uv sync --locked --python 3.12 --extra parquet --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
uv run --locked --no-sync pytest -q tests/test_hstack.py tests/test_legacy_photoz.py
out=$(mktemp -d)
for suite in table psf; do
  for arm in stock scope; do
    PYTHONPATH=. PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 uv run --locked --no-sync --with photutils==3.1.1 --with matplotlib==3.11.2 python docs/benchmarks/development362/upstream.py "$suite" "$arm" "$out/$suite-$arm.json" || exit 1
  done
  cmp "$out/$suite-stock.json" "$out/$suite-scope.json" || exit 1
done
```

## Remaining assumptions

Use standard library bindings, registries and descriptors, valid stable
array storage and the default memory allocator. Avoid simultaneous writes,
concurrent independent patches, introspection of temporary wrappers,
tracing and async tasks sharing the same active context. Allocation
failure, forged strides pointing outside an allocation, refcounts, private
implementation hooks, stack traces and warning locations remain outside
the contract. The checks are evidence for these inputs and releases.
They do not establish equivalence on all tables.
