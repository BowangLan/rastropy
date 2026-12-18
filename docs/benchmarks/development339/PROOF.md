# FITS parity contract

These are optional scopes on CPython 3.12 and Astropy 7.2.4. The contract
covers ordinary objects produced by the installed Astropy API. It assumes
the original classes, descriptors, builtins, copy protocol, configuration
and regular expressions, the owning main thread, enough memory and no
concurrent mutation. It allows public edits and configuration changes
between operations. The scopes recheck the active context and restore
methods they still own on normal and exceptional exit.

## Card indexing

[Python wrapper](../../../src/rastropy/_fits_fields.py) ·
[Rust scanner](../../../rust/src/fits_fields.rs) ·
[Tests](../../../tests/test_fits_fields.py)

The reference evaluates keyword, value and comment before tuple indexing.
The wrapper keeps that final operation in Python, including negative indices,
slices, invalid types, out-of-range failures and a user-defined
`__index__` that inspects or changes the card. A failed index still leaves
the three fields populated if parsing succeeded. Reading the properties
directly stays with Astropy.

* The cached path requires an exact Card, no field specifier, exact string
  keyword and comment, and a string, bool, integer or float value. Read the
  current validated whitespace flag on every operation. Trim string values
  and comments only in the returned tuple when requested. The raw stored
  values remain intact.
* A missing field additionally requires ordinary unmodified state, a
  single 80-character printable ASCII image, no conflicting cached spelling,
  a live boolean record-keyword setting and no deprecated configuration
  alias. With missing or unvalidated settings Astropy performs its own
  initialization, warnings and validation. No field changes before the
  scanner and conversions succeed.
* The admitted keyword has one to eight uppercase ASCII letters, digits,
  underscores or hyphens, space padding and the standard equals-space
  indicator. Special keywords and quoted record-like text containing
  `: ` go to Astropy. A quoted value admits exactly two quotes, so slashes
  inside have one interpretation. An extra quote even in a comment is
  excluded. For example, in `''/'` the upstream nonempty alternative can
  consume the slash. Boolean tokens are exactly T or F.
* Numbers have an optional sign, decimal digits with at most one point
  and at least one digit, and an optional signed exponent with digits.
  No internal whitespace is allowed. D and d convert to E. Python's
  `int` and `float` perform conversion, including signed zero and overflow.
  Preserve the original spelling separately. The Astropy numeric regex
  consumes spaces before a comment slash only without an exponent.
  Consume the first separator after a value and trim the comment's outer
  spaces. Parsing of other forms, including complex numbers, blank values,
  long strings and invalid syntax, remains with Astropy.
* Conditional on the scanner fields matching those captures, populating
  only missing slots reproduces the ordered dictionary state. The spelling
  changes with a missing value. The next lookup starts from that new state.
  The correspondence between the scanner and the complete upstream regular
  expressions is a review and testing obligation.

## Header copies

[Python wrapper](../../../src/rastropy/_fits_header_copy.py) ·
[Rust loop](../../../rust/src/fits_header_copy.rs) ·
[Tests](../../../tests/test_fits_header_copy.py)

The reference creates a Header by appending an independent shallow copy
of every card in order, then optionally calls `strip()`. The path accepts
a boolean strip argument, an exact Header, an ordinary list of 8 through
262,144 exact Card instances with ordinary dictionaries of at most 32
string keys, no double-underscore attributes and no custom copy hooks.
Each cached keyword must already be canonical, including the empty key,
and each field specifier must be absent (None). Unparsed keywords,
record-valued cards, alternate reducers and unsupported states delegate.

Under the stock CPython reduction protocol a slotless Card is allocated
without calling its initializer and its dictionary is updated shallowly.
Each occurrence gets a fresh object and dictionary. Nested values still
share references. The wrapper also ensures the same empty class slot-name
cache after success. Both `copy.copy(header)` and `copy.deepcopy(header)`
use Astropy's own delegation to this method.

Initially the positions of any keyword form the empty sequence. At step
i, appending the canonical keyword adds i to just its sequence. All other
sequences stay fixed. By induction the final index contains exactly the
matching positions in source order, even for repeated object identities,
blank cards and duplicate keywords. No record index entry is needed.
The new Header starts with Astropy's default state, including an unset
modification flag. Astropy handles stripping on the new object.

The copy tests cover both sides of the 8 and 262,144 position limits
and the 32-attribute limit. The largest case repeats a single Card.
For each output they check every position and dictionary, count distinct
card identities and update the final occurrence without changing the
source or first copy. The 262,145-position input uses Astropy.

## What is proved and what was tested

[Seven symbolic checks](prove.py) require satisfiable premises and an
unsatisfiable negation for each claim. They cover the empty index, the
inductive update, count bound, duplicate order, a write to one of two
fresh shallow copies, conditional field publication and readiness before
indexing. They assume canonical keys, distinct allocations and valid parsed
fields. They model references and sequences abstractly. They do not verify
the compiled extension, object allocation, parser or runtime hooks.

The [deterministic sweep](sweep.py) generated 20,000 card images, with
partial reads and two subsequent indices per image under each whitespace
setting. Both implementations produced the same [state digests](sweep.json).
Each setting gave 28,455 successful reads, 4,763 IndexError and 6,782
VerifyError outcomes. Digests include warning categories and messages,
exception names and text, typed fields, float bits and ordered instance
state after each access. A separate short-token test enumerates 16,105
strings of length zero through four over an 11-character alphabet and
compares every admitted token in a fixed surrounding card.

On the pinned Linux environment both runs of Astropy's header, connection
and table suites passed 549 tests each with 11 skips. Two huge heap tests
were excluded after the unrestricted run exhausted resources. The combined
run recorded 3,049 Rust card decodes, 33,315 cached field reads and 74
native header copies. The [table and notebook protocol](METHOD.md) and
[CCD protocol](../development340/METHOD.md) list the observables checked
on real files.

Open obligations include arbitrary private-state injection, class or
configuration monkeypatches during a call, asynchronous exceptions,
allocation failure, GC and tracing callbacks, identity of immutable
scalars, warning stack locations outside the measured cases and hidden
notebook state. The checks give empirical evidence on the tested inputs.
They cannot establish equivalence on every image or Astropy workflow.

From the repository root after the release build, run the following on
CPython 3.12 with the locked development dependencies.

```sh
study=docs/benchmarks/development339
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked python -B "$study/sweep.py" | cmp - "$study/sweep.json"
uv run --locked python -m pytest -q tests/test_fits_fields.py tests/test_fits_header_copy.py
uv run --locked python -B "$study/upstream.py" stock
uv run --locked python -B "$study/upstream.py" scoped
```
