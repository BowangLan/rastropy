# What the table stack guarantees and what remains open

## Reference and observable contract

The oracle is Astropy 7.2.4 on Linux x86-64 with CPython 3.12.16
and NumPy 2.5.5. Gammapy 2.2 provides an actual downstream binding.
The [supported domain](../../stacking.md) requires stable, ordinary
arrays, sufficient memory, standard Astropy behavior and no concurrent
writes to class bindings, input values or metadata. See the
[adapter](../../../src/rastropy/table/_stack.py) and
[Rust copy routine](../../../rust/src/stack.rs).

The public Astropy entry point still validates options, normalizes
table-like arguments, returns a lone input unchanged and merges table
metadata after the stack. The active main-thread context changes just
the internal assembly step. On decline, Astropy handles the entire
assembly. This includes unequal schemas, mixed dtypes, masks, time
scale or location changes, display formats on numeric columns, unsupported
mixins and indexed numeric columns. The local callable has its own
identity so that ordinary and deep imports and serialized workers can
retrieve it. The temporary helper identity is observable.

Require the same table and column classes for a fixed input class,
shape, order, dtype, units, captured info attributes, warning records
and selected failures. Compare complete data bits including both
timestamp parts. Require independent result storage, the same observed
input caches and equivalence under subsequent writes. Astropy performs
the final insertion, including its ownership and metadata rules.

## Proof by construction and machine-checked obligations

For a given common column, let p be the size of the already copied
prefix, and n be the size of the next chunk, in bytes. The empty prefix
covers no output. Appending n bytes covers [p,p+n), which is adjacent to
the old prefix and disjoint from all later chunks. Empty chunks preserve
p. By induction, the resulting ranges partition exactly the first sum
of chunk lengths. For fixed row size this yields the row mapping
`result[sum(previous lengths) + i] = current[i]`. A zero-width cell
still has the row count supplied by the input tables.

For component width w, input byte i maps to
`w * floor(i / w) + w - 1 - (i mod w)` within the chunk. Width one
copies as is. Every component in a nonnative type is reversed once.
The map is an involution and preserves the component number. A complex
pair therefore keeps the real and imaginary values in their original
lanes. The same identity map on the two native float64 time columns
sends the two halves of each Julian date to the same result row.
No summation, epoch conversion or floating-point reinterpretation
is needed. Rust uses checked sums, validates complete components
before allocating, borrows only byte slices and owns its result.

The [Z3 model](proof.py) verifies that the premises of each query
are satisfiable. It finds no counterexample in [33 queries](raw/proof.json)
for disjoint ranges, appended coverage, zero length, the capacity bound,
paired epochs and the four component widths. Rust unit tests compare
the implementation to an independent XOR index expression at every
aligned cut in a 256-byte buffer. These results establish facts about
the model and sampled implementation behavior. They do not prove a
compiler refinement, ndarray layout, Python object lifetimes, metadata
merge or public equivalence.

## State and empirical observations

* Astropy normally constructs an entire array of dummy J2000 dates
  before replacing every row. The adapter asks the original Time
  info handler for a length-zero template and supplies both packed
  Julian-date arrays before publication. It looks up every source
  at its own scale, preserving the corresponding cache entry. This
  relies on the pinned time format storage. The standard output table
  copies the column. The result does not alias the source.
* For ordinary empty column metadata, an identical unit and no
  description or format, the ordinary merge leaves the first column's
  attributes unchanged. The adapter materializes the metadata descriptor
  on each input even in that case. More complex metadata uses the original
  merge implementation. Mismatched units in a plain Table retain the
  reference warning and labeling behavior. See the
  [direct tests](../../../tests/test_vstack.py) for conflicts under all
  policies, exceptions including their cause and context types, nested
  scopes, restoration, worker threads, disabled acceleration, mutations,
  endian order, complex values, empty chunks and a UTC leap second.
* [Fermi](../../../benchmarks/fermi_stack.py) compares an isolated
  stock process with a fresh wheel installation and checks every warmup
  and trial. Snapshots include all result columns, selected rows, layout,
  metadata, input and post-call state, log and warning observations.
  Digests over the input chunk snapshots cover intermediate chunks
  as well as the first and last. Hash comparisons assume SHA-256
  collision resistance. The [independent check](oracle.py) reads FITS
  record offsets directly and selects energy in MeV. It uses a distinct
  Astropy TimeDelta construction to recover the stored binary64 pairs.
  Separately it subtracts whole mission days and compares with a
  long-double elapsed TT calculation. The [largest residual](raw/oracle.json)
  was 8.76 picoseconds. The underlying coordinate and energy calibration
  remains that of the input product.
* [H.E.S.S.](hess.py) reads four complete Gammapy EventLists, compares
  every update, metadata, the full separation array and selection near
  the Crab Nebula, then mutates both a position and a timestamp. Both
  modes include ordinary metadata conflicts. The first pair of lists
  shares big-endian columns. Later pairs contain both byte orders
  and delegate. Combining all four at once uses Rust. The [saved
  observations](raw/hess.json) include both call patterns.
* [ZTF](survey.py) independently hashes each sequence of input chunks
  and matches the five complete output arrays to those hashes. It
  compares units, references to the parent, shape, storage independence,
  warnings and input bytes again. This extra study shares an interpreter
  with the reference. The checked [limits](boundaries.py) use repeated
  inputs and reversed column names to validate the capacity guards.

## Remaining risks

Exact numerical copying assumes well-formed arrays, valid nonoverlapping
component encodings and Astropy's current result-type rules. These
observations do not establish every possible input trace, malformed
private object, custom global merge rule, adversarial callback, cache
tampering, resource failure or change in dependency internals. First
imports, traceback frames, transient allocation and private object
identities can differ. Other interpreters, endianness and dependency
versions have no general proof. An earlier isolated guard-cleanup
assertion also saw a difference in x87 history. Its cause is unresolved.
The [initial suite](initial/raw/complete.log) and
[separate ambient checks](raw/ambient.log) retain that evidence.
