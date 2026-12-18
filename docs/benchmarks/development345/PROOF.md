# Which requests preserve Astropy behavior?

The [Python dispatcher](../../../src/rastropy/table/_lookup.py) keeps
the public Astropy calls. The new [Rust lookup](../../../rust/src/index_lookup.rs#L267)
can replace just the search for a list of row numbers. The earlier
[ordered lookup contract](../development335/PROOF.md) covers index validity,
threading, control flow, conversion of strings and fallback. The separate
[slicing contract](../development336/PROOF.md) covers copying selected rows.

## Additional conditions

Assume an unmodified Astropy 7.2.4 installation, valid and stable input
storage on a little-endian 64-bit host, sufficient memory and exclusive
use of the scopes on the main thread. Assume the sorted index reflects
the table and has ordinary ASCII comparison semantics. FITS byte columns
decode to text on scalar access. Spaces matter. Only trailing storage
zeros may be discarded.

The new search requires a single eligible key column, 8–32 characters
per element, and an equal storage width after normalization of the
requests. Lists of eligible text scalars are padded to the key width.
Require 64 to 2,000,000 requests and at most eight index entries per
request on average. The index must use at most 32 million eight-byte
words when packed, and the result may contain at most four million
row numbers. No index or answer survives a call.

## Conditional argument

1. A byte column must be ASCII. For Unicode, Rust accumulates the
   bitwise OR of pairs of code points and tests both lanes for bits
   above the low seven. The odd final point participates in the low lane.
   Starting from zero, induction on the pairs shows that accepted text
   can be narrowed losslessly. Reject any nonzero character after a
   zero in the same element. Padded byte equality now agrees with scalar
   equality, and padded byte order agrees with the order of those names.
2. Each pass starts at the first unprocessed entry. It advances over
   all equal entries and declines on an inversion. On success the runs
   partition the sorted index into consecutive nonempty intervals.
   Each distinct name owns exactly one interval. Its exclusive end
   cannot equal the empty sentinel zero.
3. For each interval, insert at the first empty bucket in the first
   48 probes. No bucket is subsequently cleared or overwritten. The
   same key follows the same probe sequence and reaches that bucket
   before an empty one. A full key comparison prevents a hash collision
   from returning a different interval. Wrapping more than once on a
   small table is harmless. A failed insertion or search discards the
   entire tentative result. The proof needs no uniformity assumption.
4. Each match appends exactly the stored row labels in interval order.
   By induction over requests the result is the same concatenation
   as Astropy's repeated search, including repeated names. Python
   materializes lazy column metadata and converts the labels with
   `list(array)`, retaining NumPy scalar types. The new table and its
   copied index still go through the existing slicing code.
5. On decline, Python tries ordered lookup and then Astropy on the
   original request. Neither native algorithm writes through the inputs.
   In particular a missing name leaves the first failing key and its
   exception to Astropy. Out-of-domain calls may also bypass both
   native algorithms. An opt-out selects the ordered algorithm directly.

The bucket count rounds the smaller of twice the index length and
four times the request count up to a power of two. Its maximum is
2²³ pairs of 32-bit offsets, or 64 MiB. Normalized strings, row numbers,
the resulting Python list and output table use additional memory.

## What was checked

* [Z3 checks](prove.py) discharge the lane, offset, sentinel, capacity
  and output-budget arithmetic of a model. They do not verify the
  generated machine code or the Python and NumPy integration.
* [Rust tests](../../../rust/src/index_lookup.rs#L516) compare to ordered
  lookup, including every supported width, forced collisions, wraparound,
  probe exhaustion, duplicate runs and boundary failures.
  [Differential tests](../../../tests/test_index_lookup.py#L688) check
  both modes against Astropy, including missing keys, updates, reorder
  failures and subsequent state.
* The installed Astropy index suite passed 565 tests in each configuration.
  Setup, call and teardown outcomes agreed and bindings were restored.
  The audit saw time lookups, so these tests give compatibility evidence
  only. The dedicated tests and SDSS dispatch traces exercise the new path.
* The [benchmark](METHOD.md) compares every returned position with the
  source-row oracle and checks private column storage, index state,
  warnings, restored bindings and FITS digests. The [report verifier](report.py)
  checks all 384 timed and 48 audit visits against archived observations.
  Only audit visits capture the search dispatch. Timed visits retain
  slicing counts.

The argument depends on the stated upstream behavior. It does not
establish equivalence for arbitrary subclasses, a corrupt index, concurrent
mutation, allocation failure, other library versions or unobserved side
effects. Timings for successful dense batches do not predict performance
for missing or sparse keys, a cold disk or unrelated surveys.

## Replay

Run in the repository root after the [release build](METHOD.md).

```sh
export PYTHONPATH="$PWD/src:$PWD"
study=docs/benchmarks/development345
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked --no-sync python -B -m pytest -q tests/test_index_lookup.py tests/test_benchmark_charts.py
out=$(mktemp -d)
for mode in stock rust
do
  uv run --locked --no-sync python -B "$study/upstream.py" "$mode" "$out/$mode.json"
done
cmp "$out/stock.json" "$out/rust.json"
uv run --locked --no-sync python -B "$study/report.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/charts.py" --check
```

With full Git history, add `--git` to the report command to compare
the recorded source digests to the benchmark commits.
