# Keeping the positions of masked observations

## Contracts and assumptions

The reference for grouping, unique rows and aggregate callbacks is stock
Astropy 7.2.4. Existing calls to `Table.group_by` work inside
`accelerate_tables(aggregate=True)`. The local `unique` helper can take
a shorter path. An already imported Astropy `unique` keeps its binding
and calls the scoped grouping method. The [new reader option](../../table.md)
is an extension. Its independent specifications are a scalar classification
of every visit and an Arrow preparation followed by ordinary Astropy calls.

Assume valid immutable local input, enough memory, the documented floating
point environment, standard library bindings and no concurrent modification
of arrays, metadata or globals. The [decoder assumptions](../development249/PROOF.md)
on levels, encodings, bounds and dictionary validation still apply.
A requested record has an int64 ID and count and four non-null lists of
exactly that length. Duplicate IDs do not merge during eligibility testing.
The Python interface accepts a positive int32 minimum and an optional
nonnegative record limit. A limit clips the input before any cuts.

* The [masked fast path](../../../src/rastropy/table/lightcurve.py)
  needs the PyArrow 23.0.0 layout, compatible native hardware, positive
  counts, at most 16 million physical values per admitted leaf and
  `preadv` with up to 96 MiB of combined compressed visit data per group.
  The reader still validates the touched chunks beyond a partial prefix.
  Empty lists, unsupported encodings or a declined native group go
  through Arrow for the whole requested part of that group. A valid
  zero limit reads no data groups. Requested nulls and length mismatches
  are errors. No promise extends to corrupt input or error precedence
  for multiple simultaneous defects.
* The [direct copy](../../../src/rastropy/table/__init__.py) additionally
  requires NumPy 2.5.5, accepted integer keys and metadata, a table
  without table-wide masking, and 4,096 through 32 million rows. A
  masked payload must be a one-dimensional ordinary numeric MaskedColumn
  with contiguous data, an equally shaped contiguous boolean soft mask
  and no indices. Hard masks, masked keys, strided storage and custom
  behavior are excluded from this shortcut. Existing routing still
  determines whether an earlier grouping path or Astropy runs.

## What is proved

[prove.py](prove.py) checks satisfiable hypotheses first and requires Z3
to return `unsat` for the negated conclusion under those hypotheses.
Run from the checkout with

```sh
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 \
  python docs/benchmarks/development274/prove.py
```

| Formulas | Count | Domain and conclusion |
|---|---:|---|
| Finite and positive | 3 | For every binary32 and binary64 word the magnitude bits are below the infinity encoding exactly for finite values. The positive finite error test is exact for binary32, including subnormals and both signed zeros. |
| Mask polarity | 1 | The complement of the conjunction of four one-bit flags is a byte equal to zero exactly for a good visit. |
| Page slice | 3 | For any intersecting record and clipped page within the bound, local offsets are in range, continue at the next original slot and finish exactly at a covered record end. |
| Provisional record and commit | 4 | Valid counts never exceed visited slots. Skipping a short record cannot affect eligibility. Committing or truncating at the end yields precisely the specified output length. |
| Row gather | 5 | Given valid spans and widths of 1, 2, 4, 8 and 16 bytes, every data byte comes from the same original row as its mask with byte position unchanged. |
| Unique | 2 | The last row of the final nonempty span is the last group row. Singleton groups occupy exactly one span of one row. |
| Key order | 8 | Given the decoded unsigned word, the sign-bit transforms preserve numeric order for every pair of signed or unsigned 8, 16, 32 and 64 bit keys. |
| Batch offsets | 2 | Subtracting the batch start preserves each group length and maps every local index to the same original row. |
| Batch progress | 2 | Given at least one complete group within the row budget, clipping by the group budget consumes at least one group and strictly decreases the remaining count. |

### Composition argument and remaining obligations

1. The [Rust reader](../../../rust/src/parquet/visits.rs) starts with
   ones and intersects finite time, finite positive error, zero flags and
   finite magnitude in physical order. Assume the parser covers each
   leaf once, with coincident record boundaries even across different
   page cuts. Good totals include rejected records. For each eligible
   length append **every** magnitude word and the opposite flag in
   lockstep. At each page boundary the pending tail is the original
   prefix of the unfinished record. On its last page commit both tails
   only if the accumulated valid count reaches the minimum. Otherwise
   truncate both to the previous length. Induction over page fragments
   gives aligned values and masks and one original length per retained
   record. Separate concatenation of the data and mask preserves that
   relationship across groups.
2. Assume stable ordering of all [complete runs](../../../rust/src/table_runs.rs)
   by key and correct merging of equal neighbors. The ordered runs
   partition the sorted rows and retain source order for equal keys.
   A dense stable permutation is the same argument with one-row spans.
   Reusing one plan for data and mask therefore preserves the hidden
   values as well as the visible observations. The unique shortcut takes
   the first, last or sole original row as requested.
3. Astropy supplies the empty slice template. Restoring its fill storage
   directly matters because a float32 column can have a float64 default
   fill scalar. Column reconstruction, lazy state, ownership, metadata
   copying, callback behavior, warning policy and scope restoration are
   obligations of the Python implementation. They are tested empirically.

4. The [batched reducer](../../../src/rastropy/table/grouped.py) was
   added after timing. For a checked, strictly increasing partition,
   the next group fits because it has at most 4,096 rows. Searching to
   the right of the inclusive ten-million-row bound and stepping back
   one position gives the last admissible exclusive boundary. Cap the
   number of groups at one million and start the next batch at the
   previous exclusive end. Each output row belongs to exactly one
   batch. Subtract the same offset from each start and slice the values
   and mask together. Each group's floating-point order is unchanged.
   Use only under the usual immutable-input assumption throughout the
   entire call, including between snapshots. A decline discards the
   temporary output and delegates the column in full. This covers at
   most 32 million rows and four million groups for non-clipping
   masked reductions. Clipping retains its own native checks.

The 30 formulas do not prove parser, allocator, stable-sort, compiler,
floating-point reduction or Python behavior. They do not establish the
correspondence of every compiled path to the mathematical model. See
the [masked callback study](../development273/PROOF.md) for separate
reduction assumptions. Timing cannot establish semantic equivalence.

## Reproducible differential checks

* [Reader cases](../../../tests/test_masked_visit_reads.py) compare both
  backends against scalar decisions, integer views of float32 data,
  validity, totals, writeability and independent table buffers. They
  vary prefix, cut, encoding and fallback, including empty, missing and
  inconsistent lists, adapter misuse and specified exceptions.
* [Copy and unique cases](../../../tests/test_table_run_gather.py)
  exercise dense and run plans, custom and default fills, all and no
  missing values, hidden NaN payloads and negative zero, metadata, group
  keys and boundaries, serialized state, subsequent edits and exclusions.
  [Buffer tests](../../../tests/test_native_buffers.py) cover native
  argument checks including misalignment.
* [Batch tests](../../../tests/test_masked_group_batches.py) compare
  two precisions and eight operations under tight artificial budgets
  against a single Rust snapshot. At 10,000,001 rows, the standard
  deviation comparison uses Astropy for every group. The last group
  is then masked completely to check that no partial result escapes.
* The [survey audit](regions.py) uses the [five pinned files](../development249/raw/shards.json).
  It builds predicates with Arrow compute, counts via prefix differences
  and compares every retained ID, length, hidden and visible bit pattern
  and mask. For bounded working memory it compares stock and scoped
  grouping per 32,768 input records. It checks table state, keys,
  boundaries, unchanged inputs, dispatch and restoration. This comparison
  does not group across batch boundaries or test callback outputs for
  all five files. The [timed study](METHOD.md) covers those outputs for
  three prefixes of one file.
