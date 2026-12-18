# Packed table selection and its limits

## Contract and assumptions

The reference is Astropy 7.2.4 on the [pinned slicing runtime](../development336/PROOF.md)
with NumPy 2.5.5. The public call is `table[positions]` within
`rastropy.accelerate_indexed_slicing()`. The scope temporarily replaces
two class methods. The [existing guard](../../../src/rastropy/_index_scope.py)
limits acceleration to the owning main thread and active context. Other
threads can observe the temporary binding. Assume stable objects, ordinary
unmodified dependencies, valid NumPy storage, no concurrent mutation or
reentrant callbacks and sufficient memory. Neither timing nor allocation
behavior is preserved.

The record copy requires all of the following.

- An exact unmasked Astropy Table, 2–256 ordinary scalar Columns, plain
  metadata, no units and normal index copying. Indexes must satisfy the
  [existing checks](../development336/PROOF.md) and use one column each.
- One owning one-dimensional C-contiguous structured ndarray with
  1–10,000,000 records. The fields must cover the record in table order
  without gaps, overlap, titles or trailing padding. Each column must
  share that owner with the same shape, record stride, exact start
  address and scalar dtype up to byte order. Root and column dtypes can
  differ in byte order on a FITS read. The column determines interpretation.
  Only Boolean, integer, float, complex and fixed-width byte or Unicode
  strings qualify. A record is at most 4,096 bytes.
- From 4,096 to 4,000,000 nonnegative in-range positions. Use an ordinary
  [list of integers](../development336/PROOF.md) or a one-dimensional,
  aligned contiguous native NumPy intp array. Total output field bytes
  must fit 512 MiB. This limit excludes indexes and other Python objects.

A failed layout or buffer check leaves selection to the column path.
Eligible list normalization and relabeling are independent. A repeat
position can use the packed copy even if Astropy must relabel the index.
Pass `records=False` for the former column path. Passing `lists=False`
disables both list normalization and the packed copy. Check for
`table.gather.records | rust | packed` in a dispatch audit or inspect
`owner.counts["record_gathers"]` on the slicing scope.

## Conditional proof of the byte mapping

Let S be the stride in bytes. For a field of width w at offset o,
0 ≤ b < w and output position j, the required byte is at
`positions[j] * S + o + b` in the owner. The field offset and stride
checks imply this is exactly the address of that byte in the Column.
The [Rust kernel](../../../rust/src/record_gather.rs) prechecks all
positions and buffer lengths and excludes overlap with any destination.

Each tile has capacity floor(32768 / S). Its runs start at the first
unprocessed position and extend only over successive source rows. By
induction on run length the row d places after its start p is p + d.
A contiguous copy therefore places the required byte at
`(j - tile_start) * S + o + b`. At least one position is processed per
run. Runs partition a tile and tiles partition the request, including a
short final tile. Duplicates in the source use distinct output positions.

Splitting at offset o starts a new chunk every S bytes. The last shifted
chunk has S − o bytes, at least w. The w-byte copy writes to
`j * w + b` in the separate result column. No arithmetic is performed
on the payload. Float bit patterns and the column's byte order survive.
The [Z3 model](prove.py) proves six integer arithmetic claims for this
argument including capacity, the run identity, chunk and destination
bounds, disjoint rows and 64-bit size limits. It assumes the loop
invariants above. It does not verify the compiled Rust or Python code.

## Empirical validation

- [Rust tests](../../../rust/src/record_gather.rs) enumerate all 256
  four-position sequences over four rows, exercise odd widths and
  tile boundaries, and check that rejected calls leave output unchanged.
- [Differential tests](../../../tests/test_index_relabel.py) compare list
  and array inputs at 4,095 and 4,096 positions and around Astropy's
  60% index rebuild threshold. They check byte patterns, metadata
  aliasing, base ownership, flags, index internals, post-slice writes
  and errors, warnings, repeated positions and invalid requests. FITS
  round trips check detached and reordered fields and two single-column
  indexes. [Buffer tests](../../../tests/test_native_buffers.py) also
  cover unaligned inputs.
- [Upstream replay](upstream.py) produced identical setup, call and
  teardown outcomes on 565 Astropy index tests in each mode. These tests
  exercised no packed copies and only check wider compatibility.
- The [SDSS driver](measure.py) checks the position oracle, input and
  selected index state, column data, ownership and written file hashes.
  The [verifier](report.py) checks the raw records against the archived
  Astropy observations and [independent FITS hashes](../development346/oracle.json).
  Dispatch tracing runs in the audit round. Owner counters also cover timed calls.

## Open obligations

NumPy advanced indexing, Column finalization, metadata copying and
Astropy index maintenance are version-specific assumptions tested on
examples. In particular Astropy may raise when modifying a relabeled
index. Parity requires reproducing the failure and resulting state.
The tests do not prove all sequences of future mutations, private
attributes, reference lifetimes, reflection, unusual memory sharing,
asynchronous interruption, out-of-memory behavior or arbitrary extension
hooks. The benchmark covers one SDSS schema and overlapping requests.
It provides no estimate of how frequently other catalogs qualify.
