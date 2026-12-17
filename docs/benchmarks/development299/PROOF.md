# Why the unit optimization can preserve a result

The [scope](../../../src/rastropy/_unit_text.py) targets the
[7.2.4 grammar](https://github.com/astropy/astropy/blob/v7.2.4/astropy/units/format/generic.py),
[lookup and error paths](https://github.com/astropy/astropy/blob/v7.2.4/astropy/units/format/base.py)
and [suggestion algorithm](https://github.com/astropy/astropy/blob/v7.2.4/astropy/utils/misc.py).
See the [public unit format guide](https://docs.astropy.org/en/stable/units/format.html)
for examples.

## Domain and observations

Use the locked Astropy in one synchronous main-thread context, with
ordinary dictionaries, immutable built-in string keys, unmodified
formatters, built-in units and difflib, and enough memory. Custom units
and aliases may be enabled and disabled *between* calls. Do not modify
the registry while a call is running. Use the ordinary nearest-even
binary64 environment. During a scope the concrete Generic and FITS
classes have temporary class methods. The original constructor, public
class, unit registry, direct name lookup and strictness policy stay in
Astropy. The environment switch `RASTROPY_DISABLE_ACCELERATION=1`,
the reference backend and debug parsing bypass the corresponding
recognizer. The suggestion hook is separate.

Observable checks cover the result type, scale type and value, ordered
base identities and powers, string forms, selected object attributes,
hash and decomposition, warning category, message and location, raised
type, text, notes and cause type, independent mutable results, registry
identity and method restoration. Some measurements use a smaller
[observation set](METHOD.md). A digest only checks its recorded fields.

## Arithmetic proved in a model

Write `m` for the ASCII query length after lowercase conversion and `n`
for a candidate's Unicode code point count after Python lowercasing.
The query has 1–128 characters. There are at most 8192 keys. Each
lowercase encoding has at most 256 UTF-8 bytes on the Rust path.
ASCII bytes cannot appear within a non-ASCII UTF-8 character. Thus
counting just ASCII bytes gives every possible query match. For each
code point `c` the running counter consumes exactly
`min(query_count[c], seen_count[c])`. The base case is zero and the
one-step induction is in [prove.py](prove.py).

SequenceMatcher's non-overlapping blocks can pair an occurrence at
most once. Summing the per-character bound gives
`matches <= overlap <= min(m, n)`. The lengths are small enough for
exact conversion of the score numerator and denominator to binary64.
The filter may remove a name when `5 * overlap < 2 * (m + n)` or
when the same inequality already holds for the shorter length. Either
implies `4 * (m + n) - 10 * matches >= 2` by integrality.
Allowing an absolute division rounding error of up to `2^-53` still
leaves the rounded score strictly below Python's `0.8`. Ties survive.
Z3 checks the induction step, summation bound, counter and product
ranges, gap, rounding implication and tie condition. Each query requires
a satisfiable domain and an unsatisfiable negation. These are arithmetic
models. Relating the [Rust code](../../../rust/src/unit_text.rs) to
the models and the contract of difflib is a separate manual argument.

## Conditional equivalence arguments

* For an ASCII query accent stripping is the identity. The heuristic
  that removes a trailing `s` takes precedence over the score, so keep
  every exact singular even below the cutoff. Keep all case variants
  of each survivor in dictionary order. The eliminated candidates could
  never reach the cutoff. Astropy still computes the final scores,
  ties, spelling, deprecation handling and message. A cache hit requires
  the same format, same query and same ordered tuple of key identities.
  Strong tuple references prevent address reuse, and string contents
  cannot change. With an empty deprecation set the suggestion only
  depends on these names. Values are irrelevant to this message.
  The cache stores at most 128 strings per format and clears on exit.
  It never caches unit objects, parse failures or warning instances.
* The recognizer sees the string after Astropy's preprocessing.
  It admits at most 256 ASCII bytes. An operand consists of letters
  and underscores, excluding function names, with an optional signed
  one- or two-digit integer power, compact or following `**` or `^`.
  An explicit power can have parentheses. Each product allows 1–16
  operands joined by spaces or a star, and an optional pair of outer
  parentheses. One slash is allowed. A leading slash takes one operand
  or a grouped product. Optional `10**n`, `10**(n)` or `10±n` use
  integer exponentiation. Generic also admits a leading `1` or positive
  scientific notation with up to nine digits on each side of a decimal
  point and a one- or two-digit exponent. `1 (m)` is excluded because
  the reference lexer and parser take another production there.
* Given the same tokenization, names resolve by the live registry for
  these characters. Every operand must resolve to an exact built-in
  instance from the allowlist. A lone operand evaluates identically by
  the original power operator. Induct on the number of operands. The
  grammar multiplies the first by the reduced suffix, exactly the
  right fold used here. Powers are evaluated in input order. Division
  applies the original `Unit(left / right)` and inversion applies
  `** -1`. The final action uses `Unit` or the original
  `CompositeUnit(scale * result.scale, result.bases, result.powers)`.
  No commutativity, reassociation or independent scale arithmetic is
  assumed. Failed recognition or lookup returns control to Astropy
  before evaluating any partial product.
* The owner token and thread check restrict dispatch. A nested scope
  leaves ownership with its outer scope. The `finally` block resets
  the token, clears the tables and deletes only wrappers still owned by
  the scope, exposing the inherited methods again.

## Empirical evidence and unresolved obligations

[Tests](../../../tests/test_unit_text.py) compare two visits per input,
malformed syntax, strictness modes, Unicode, registry and alias changes,
mutable fields, cutoff ties, singulars, capacity limits, backend and
thread changes, and unwinding. [grammar.py](grammar.py) also compares
accepted expressions directly with the unmodified parser using a fixed
seed. Of 10,000 generated attempts, 4,155 Generic and 2,646 FITS were
accepted and matched. Rejected generated attempts contribute no matches.
During development the generator exposed the ambiguous `1 (` prefix.
The exclusion has a regression test.

A second check takes **every name** in each default registry and forms
a ratio, a scaled inverse square, a grouped product with division and
a power of −99. The 4,655 Generic names produced 16,696 accepted
expressions and the 766 FITS names produced 2,976. Every acceptance
matched the unmodified parser. The other 2,012 attempts comprise 892
syntax declines and 1,120 lookup declines. These samples can overlap
the generated examples. See the [exact counts](grammar.txt).

[upstream.py](upstream.py) runs
all twenty of Astropy's unit test modules in separate stock and scoped
processes. On the locked local environment each had 3,823 passes, 23
skips and three expected failures. The test IDs, setup, call and teardown
outcomes and expected-failure flags matched exactly. The accelerated
run included 261 Generic recognitions, ten FITS recognitions and 622
suggestions, of which 590 reused a previous result. The upstream
comparison checks test outcomes. It does not compare warning messages
from the entire suite or imply coverage of the skipped tests.

There is no exhaustive proof of grammar inclusion, Python exception
equivalence, descriptor changes or the native bindings. Private PLY
state, lazy caches, stack traces, identity of temporary strings, patched
functions, hostile keys, out-of-memory behavior, concurrent changes and
reentrant callbacks fall outside the argument. Aliases, custom objects,
other formats, unsupported syntax and sizes may use Astropy, including
its ordinary failures. A software upgrade needs a fresh comparison.
