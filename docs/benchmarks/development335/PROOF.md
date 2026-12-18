# What the name lookup preserves

The [entry point](../../../src/rastropy/table/_lookup.py) intercepts
one internal method of Astropy 7.2.4. Upstream
[TableLoc](https://github.com/astropy/astropy/blob/v7.2.4/astropy/table/index.py#L1155-L1278)
loops over requests and extends a list with the result of
[SortedArray.find](https://github.com/astropy/astropy/blob/v7.2.4/astropy/table/sorted_array.py#L136-L169).
A miss raises a KeyError for the first missing value. Astropy still handles
the public indexing syntax, scalar and list distinction, table construction,
assignment, warnings and exceptions.

## Conditions for the Rust path

* Use a synchronous main thread, standard bindings, little-endian host,
  64-bit NumPy indices and the original full unfrozen SortedArray.
  The [existing scope and integer rules](../development258/PROOF.md)
  apply to ownership, restoration, disabled contexts, key metadata and
  row labels. The two local table subclasses use the same lookup logic.
* Use one fixed-width byte or native Unicode key column. The stored
  width must be 1 through 32 characters. Every value must contain only
  ASCII with zero padding confined to the end. Spaces count. Check the
  entire live column for encoding and ordering on each call.
* A list must contain only ordinary Python or NumPy strings with no NUL,
  all fitting the index width. Alternatively supply a one-dimensional,
  aligned native Unicode ndarray or plain Unicode or byte Column
  with at most 32 characters per item. The stored request width must fit
  the key width rounded up to eight characters. A byte ndarray iterates
  as bytes. A byte Column decodes individual values into text. Delegate
  the former to preserve the different match rules.
* Require 32 through 2,000,000 requests. Limit the index to
  `max(65536, 512 * request_count)` rows and 32 million packed words.
  The result may contain at most four million labels. A failed guard
  or missing name delegates the entire original request. There is no
  partial handoff and no cache.

## Argument under those conditions

Assume valid stationary storage, enough memory and the usual scalar and
binary-search behavior of the installed NumPy and Astropy versions.
In particular assume that fixed-width ASCII comparisons with the admitted
text scalars use lexicographic order, with trailing storage zeros ignored.

1. ASCII decoding preserves each nonzero character. With no interior NUL,
   appending zeros makes a proper prefix sort before its extensions.
   Equal padded sequences denote equal names. A different next character
   decides the comparison regardless of later padding.
2. [Rust](../../../rust/src/index_lookup.rs) packs each consecutive eight
   bytes into a big-endian signed integer. The high bit of every byte is
   clear. Integer order within a word therefore matches byte order, and
   the first differing word decides the complete name comparison.
3. The first word is sorted across the whole column. Each later word is
   sorted within the interval sharing the previous words. Interleaving
   eight independent lower-bound searches on the first word leaves each
   search in its own interval. Subsequent searches restrict the interval
   to the requested prefix. Induction gives precisely the contiguous
   block with that name, in the original index's order. Equal or repeated
   requests concatenate complete blocks, including duplicate row labels.
4. Building a list from the resulting native int64 vector preserves the
   NumPy scalar class. A successful lookup materializes missing lazy
   metadata by slicing the same key and label Columns. A miss discards
   the private output before Astropy processes the original requests and
   their side effects. Astropy receives the complete row list for reads
   and writes. The next lookup uses the current index.

## Evidence and limits

[Eight solver checks](prove.py) establish order and equality of the
one-to-four-word encoding, lossless low-byte extraction on admitted code
points, the packed address bound and the two lower-bound arithmetic
obligations. Reproduce with uv.

```sh
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python docs/benchmarks/development335/prove.py
```

The [differential tests](../../../tests/test_index_lookup.py) exercise
both Table types, local classes, all word boundaries, similar prefixes,
empty names, spaces, duplicates, strided and read-only requests, column
and index state, stale proxies, mutation and failure cases. The
[buffer tests](../../../tests/test_native_buffers.py) and Rust tests cover
alignment, ownership, invalid encodings and small exhaustive searches.
The [measurement protocol](METHOD.md) checks complete lists against a
second oracle and compares table and file digests to Astropy.

The solver models integer and bit-vector expressions. It does not verify
Rust or Python source, memory safety, scalar promotion, copying and
metadata side effects, the extension boundary or all downstream behavior.
These rely on assumptions, code review and tests. Concurrent mutation,
replaced internals, corrupt objects, memory exhaustion, exact traceback
frames and introspection of the patched binding are outside the claim.
No result implies parity on all possible inputs or a population speedup.

### Assignments and failures

In the pinned environment, replacing 32 Unicode names through `table.loc`
updates the index and previously acquired proxies see the new labels.
A missing key raises before writes begin. The same update on a byte column
can raise ValueError because Astropy compares a byte scalar to decoded text.
The test checks exception arguments, recorded warnings, the table, the
index and another query through the old proxy after that failure. Rastropy
preserves this reference limitation. Use a Unicode key column for edits.

The installed [upstream index suite](https://github.com/astropy/astropy/blob/v7.2.4/astropy/table/tests/test_index.py)
passed 565 tests both with and without the scope. The scoped execution
used four native timestamp point calls and one window call. Those tests
provide compatibility evidence. The additional differential tests explicitly
require ASCII dispatch.
