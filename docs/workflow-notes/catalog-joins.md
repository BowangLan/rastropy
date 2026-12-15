# Unreleased multi-key catalog join candidate

> Historical report. [Archive contents and limits](README.md) · [Workflow guide](../workflow-mix.md)

This isolated candidate extends the previously tested deep-import overlay on
Rastropy 0.6. It reuses the byte-identical Rust extension
`714a38aa07d3b710e44f2860bcfa4c1f097947598ec65cad17adcd0d61533ff5`.
No native build or installation occurred, and the measured 0.6 checkout stays
unchanged. This is not a new published version; final tests and source identity
are recorded separately in `validation.json`.

The final combined run passed **345 tests** with no failures or skips, including
the existing table regressions, new joins, metadata/shared-input cleanup,
information-state guards and small benchmark fixtures. Ruff passed. These tests
use bounded data; they are not a new full-wheel release validation.

## Supported matching

The existing single-int64 path remains available. The extension admits one to
eight Boolean/signed/unsigned integer key columns with equal kind and itemsize
on the two sides, including different byte orders. Complete keys must be unique
on each side; individual component values may repeat. The existing threshold
of 8,192 combined rows and existing table/option exclusions remain in place.

Keys are encoded monotonically as uint64 words, concatenated left then right,
and passed to the existing stable Rust lexicographic grouping kernel. Each
admitted group has one row or two rows from opposite sides. Vectorized group
endpoints yield the four index/missing-mask arrays for inner/outer/left/right
joins. No key passes through floating-point arithmetic. A finite key-space
bound rejects guaranteed duplicates before widening/sorting. Other duplicate
cases fall back, preserving Astropy's structured-quicksort Cartesian row order.

Output columns, masks, units and metadata use the existing Astropy construction
facade. The integer equality/order argument is conditional on the inspected
implementation, standard sorting information and stable input state. It is not
a machine-checked proof of Rust, NumPy, FFI or all Python behavior.

## Observable state and failures

Independent review exposed two real temporary-column issues, including an old
single-int64 gap. The candidate now follows Astropy's `keep_order` state:
insert the temporary ordinal, construct while column metadata can observe it,
sort/remove the output ordinal, clean up the input in `finally`, then merge table
metadata. Shared input objects with default keys include the newly shared
ordinal in construction; matching on their original unique keys is equivalent.
Explicit-key self-join failures and original destructive collision behavior
delegate to or match the reference rather than being silently repaired.

Cached column information is checked by exact canonical type before eligibility
touches its getters. Reflective custom sorting information falls back. Ordinary
public info assignment remains canonical. Private canonical-storage changes,
global implementation mutation, concurrent data/metadata changes, allocation
identity and resource-exhaustion equivalence remain separate obligations.

The tests preserve raw payload/mask bytes, integer extrema, endian/layout,
column classes/order/units/metadata, callback traces, warnings and specified
exceptions. Custom test metadata has explicit deterministic representation and
equality; warning strings are not rewritten. Input/output object relationships
are checked within each run. Original counterexamples and the initial
fixture-oracle failures are retained as historical evidence.

## Additional benchmark coverage

Five prepared cases use the existing paired/randomized A/A/R harness:

- `table_join_multi`: signed source-ID/band catalogs.
- `table_join_multi_u64`: full-width uint64 IDs and band keys.
- `table_join_multi_eight`: eight mixed integer/Boolean key fields.
- `ztf_object_join`: original ZTF object positions augmented by scalar
  cadence/instrument metadata for objects with at least 20 raw epochs.
- `ztf_object_join_io`: the same operation including warm local scalar-column
  reading, validation, selection and uniqueness preflight on every call.

Synthetic tiers are 100,000 / 1,000,000 / 10,000,000 rows **per side**. Under the
prepared 6 GiB estimate budget, the eight-key super profile explicitly uses
5,000,000 per side (10,000,000 total); a full 10,000,000 per side retains its
resource skip. Estimates are not RSS guarantees; fresh-process RSS measurements
are required before admitting the largest runs.

Observed cases preserve whole selected row groups and original scalar dtypes,
including float32 sky positions with degree units. They do not decode or
replicate lightcurve lists, deduplicate stars or perform a sky crossmatch.
Object/filter IDs are instrumental identifiers. Actual object counts replace
synthetic tier/row sizing. Nonempty unique complete keys are preflighted before
any reference join, bounding output cardinality linearly.

The `numpy_records_searchsorted` control independently matches exact structured
records but deliberately shares the Astropy output-construction facade; it is
not an independent metadata implementation. Fixture metadata records row counts,
key dtypes, observational grain and timing boundary. Missing data/resource
skips and whole-input/source/runtime identity checks remain in the harness.

**No new timing or full-survey run has been performed.** Small differential
tests and resource-estimate checks do not establish a speedup, dependent-project
coverage or the 100×/90% objective. Original import/class/storage gaps from the
base overlay also remain.

## Test-fixture incident

An initial test process exited 137 after an edge-case key list permitted a large
reference Cartesian result. Kernel OOM attribution was not established. It is
not a numerical parity verdict. Every ambiguous/error fixture is now bounded
to at most 16 rows per side, and larger unique fixtures independently verify
their output bound before either join. The event remains in the test source,
review and the publication environment-event record; raw timing reports were
not edited or restarted.
