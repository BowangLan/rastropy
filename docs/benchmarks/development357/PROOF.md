# What the header optimization preserves

The reference is [Astropy 7.2.4 Header](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/header.py).
The [Python scope](../../../src/rastropy/_fits_header_edits.py) wraps
`Header.strip` and `Header.__delitem__`. A [Rust helper](../../../rust/src/fits_header_copy.rs)
does one validated compaction. Copying is a separate operation covered by the
[copy study](../development339/PROOF.md).

## Preconditions and observable behavior

* Use CPython with the GIL on the main thread, with exclusive ownership of
  mutable state throughout the call. A scope temporarily changes class
  attributes. Calls from other threads use the original functions. The
  backend switch, nested scopes and exit on exceptions are tested. Original
  bindings are restored unless replaced by a caller while the scope is open.
* The admitted state has exact Header and Card instances, 16 through 262,144
  cards, standard list and defaultdict storage, a Boolean modification flag,
  no record-valued keyword indices or weak references to cards, and the
  audited source hashes and bindings. The native pass checks each nonempty
  index list in ascending order. Their positions must partition all cards.
  The stored keyword must equal the key and have at most eight uppercase
  ASCII letters, digits, underscores or hyphens. The empty keyword is legal.
  Card field specifiers must be absent.
* For stripping, Astropy reads NAXIS and TFIELDS in its own order to keep
  lazy parsing. Both values must be exact integers in 0 through 999.
  For a wildcard Astropy itself supplies the selection, including regex
  errors. For a slice use exact integers or None, positive step or default,
  and at least eight positions. The negative-step path in this Astropy
  version tries to reverse an iterator. Passing it through preserves its
  TypeError before any removal. Other unsupported cases defer to Astropy.
* Preserve the return value, survivor objects, order, multiplicity, content,
  identity and contents of the card list, index dictionary and its lists,
  including emptied lists held by the caller. Preserve the relative order
  of surviving dictionary keys. A nonempty removal sets the modified flag.
  A no-op leaves it unchanged. Stripping removes only the first occurrence
  of each matching name. All ordinary single-card deletions use Astropy.

## Conditional proof

Given these invariants, the lists for distinct normalized names are disjoint.
The 11 fixed names are distinct. The ten field prefixes and the axis prefix
with a canonical positive decimal suffix have no overlap with the fixed
names or each other. A count bounds the suffix inclusively. A leading zero,
a sign, an empty suffix and an out-of-range number cannot match. In particular
THEAP and THEAP1 are different. No name occurs twice in the reference loops.
After an earlier deletion the first occurrence for another name therefore
still denotes its original first card. This gives the same set of removed
positions as marking the head of each matching index list. For bulk deletion
the marked set is the reference selection in original coordinates.

Let d(i) be the number of marked positions strictly below i. The next
destination starts at zero. At each mark only d increases. At each survivor
only the destination increases. By induction the survivor at i ends up at
i − d(i). This equals its reference position after all earlier cards marked
for deletion have been individually removed. Survivor ranks strictly increase,
so every index list is the same stable subsequence with those same ranks.
A group whose last position survives unchanged has no earlier deletion and
can be left alone. Empty lists are cleared before their keys are removed.
Rust stages all replacements before editing caller storage and keeps the GIL.

[Six solver checks](prove.py) discharge base, step and bound, order, unchanged
prefix, duplicate ordinal and decimal uniqueness obligations over integers.
The proof assumes the selection, validation, and correspondence to the source
loops above. It does not verify compiled machine code, PyO3, regex translation,
the allocator, CPython internals or arbitrary Python programs.

## Empirical checks and gaps

* Rust enumerates all 65,535 masks over lengths 0 through 15 and compares
  ranks with independent popcounts. Name tests include every suffix from
  0 through 1,000 at selected count boundaries and leading zeros.
* [68 focused tests](../../../tests/test_fits_header_edits.py) include 100
  generated edit sequences, lazy headers, duplicate keywords, old references,
  warning classes and messages, exceptions and post-failure state, subsequent
  edits, corrupt index rejection, scope restoration and FITS bytes. Image
  tests cover two HDU types and three pixel types. The map fixture checks
  both poles, limits, missing values, signed bin edges and output collisions.
* The [upstream runner](upstream.py) ran Astropy's installed header, image
  and table tests in separate processes with CPython 3.12.16, NumPy 2.5.5
  and Astropy 7.2.4. Each passed 433, skipped three and deselected two
  high-memory cases, with four warnings. The scoped run observed 23 Rust
  copies, 17 strips and one wildcard deletion. This sample does not cover
  every supported combination or every public HDU method.
* File equality is checked empirically by hashes of complete bytes and
  by exact comparison in the small tests. The histogram checks count
  assignment, without certifying the scientific interpretation of Z_PIPE.
  Wall times and repeatability give no proof of functional equivalence.

Private state tampering, custom finalizers, monkey patches, tracing,
introspection of stack frames or transient edits, concurrent observers,
warning source locations, object identities of individual integer offsets,
resource exhaustion and asynchronous exceptions are outside this argument.
A rejected count can be read twice before the reference loop proceeds.
Standard parsed counts have no second read side effects. Pathological
properties and side effects require separate analysis. No claim covers
identical memory usage, allocation order or timing.
