# Unreleased named-key catalog join candidate

> Historical report. [Archive contents and limits](README.md) · [Workflow guide](../workflow-mix.md)

This isolated prototype extends the validated multi-key/deep-import overlay on
Rastropy 0.6. It is not a published release. The frozen 0.6 checkout, measured
benchmark sources and Rust binary remain unchanged; no build or installation
was needed. The reused native extension has SHA256
`714a38aa07d3b710e44f2860bcfa4c1f097947598ec65cad17adcd0d61533ff5`.
The final table source, `src/rastropy/table/__init__.py`, has SHA256
`a27c0cc1e084109558c22cb375a5126b2c09ee4a9553bd94f422a2f11a7ec6c1`.

The combined focused run passed **463 tests in 20.90 seconds**, with no failures,
errors or skips. The raw result is validation-final-alias.xml (archive file `validation-final-alias.xml`).
Ruff passed for the source, benchmark helpers and tests. This includes the prior
345-test catalog candidate plus 95 named-key cases, 21 lifetime/error cases and
two named-key workload cases. Historical base provenance is retained in
base-catalog-validation.json (archive file `base-catalog-validation.json`); its source hashes
identify that earlier candidate, not this final source. These are bounded
empirical checks, not a full installed-wheel release validation or timing run.

## Matching domain

The existing single-int64 kernel and shared-name multi-key path are retained.
The new path accepts `keys_left` and `keys_right` as plain strings, lists or
tuples containing one to eight distinct ordinary string column names per side.
Both arguments are required and `keys` must be `None`. Lists may name different
columns, or explicitly name the same column on the two sides. The paired key
columns must have identical Boolean/signed/unsigned integer kind and itemsize;
byte order may differ. Key columns are ordinary one-dimensional
`Column`/`MaskedColumn` objects with no actual masked key values.

Native matching requires unique **complete tuples** on each side; individual
component values may repeat. It supports inner, outer, left and right joins,
subject to the existing 8,192 combined-row threshold, backend switch and
container/options guards. `QTable`, custom containers/mixins/column information,
floating keys, array-valued key arguments, mismatched key widths/kinds and other
unsupported forms use the original public Astropy operation before any new
preparation or temporary-column mutation. Existing reference warnings and
specified failures remain observable. `keep_order=True` with an outer join
also stays on the public reference path.

For admitted integer keys, signed ordering is mapped monotonically to uint64;
Boolean and unsigned values retain their exact logical/integer values. Stable
Rust grouping of concatenated left/right keys yields vectorized row indexers
for groups containing one row or one row from each side. No identifier passes
through floating-point arithmetic. A finite key-space bound avoids native
widening/sorting when duplicates are guaranteed.

## Preparation, callbacks and failures

Named-key joins call Astropy 7.2.4's original
`_join_keys_left_right` **exactly once**. For `keep_order`, the input ordinal
marker is inserted before this helper, inside the same cleanup structure as
the original public join. The helper constructs fake key tables with shared
names; post-preparation missing-key, masked-key and empty-table validation uses
the reference order and error messages.

Unique prepared keys can use native matching. If duplicates or unsupported
prepared state require reference matching, the candidate continues through
`_get_join_sort_idxs` and `_np_utils.join_inner` directly. It does not call the
public reference join again, which would repeat helper metadata-copy callbacks.
Output column-name/descriptor validation precedes Cartesian indexer allocation,
matching the original error priority. A sorting `NotImplementedError` receives
the reference `TypeError` translation.

Construction switches back to the original payload tables with an empty
common-key list. Both original key columns therefore remain in the result;
name collisions receive the original suffix handling. Astropy column slicing,
mask assignment, units and metadata construction remain in use. Failed mask
assignment preserves the reference `NotImplementedError` and its chained cause.

Fake-table lifetime is observable to metadata callbacks. The final candidate
matches the inspected reference's retained validation-loop local: the left fake
table is released before payload construction, while the right fake table
remains alive through payload copying. The right table is released before public
output sorting and final table metadata merging; a construction exception keeps
it alive in the traceback frame, as the reference does. Weak-reference and
failure probes cover these stages. This is deliberate reproduction of the
current source behavior, not a general guarantee for arbitrary finalizers.

After construction, the output ordinal is sorted/removed, input cleanup runs
in `finally`, and table metadata merges after cleanup. With `left is right`,
explicit named-key joins retain the reference marker-sort failure rather than
adding the marker to common keys. The older shared-name/default-key path retains
its distinct behavior, including the newly shared marker for default self-join
keys. Existing destructive marker-name collisions delegate to the reference.

## Validation and limits

The final focused run contains these test families:

| Family | Cases |
|---|---:|
| Existing table regressions | 97 |
| Shared-name multi-key matching | 79 |
| Metadata callback state | 64 |
| Shared-input/marker cleanup | 37 |
| Canonical/custom column-information guards | 41 |
| Named-key joins | 95 |
| Fake-table lifetime and masking errors | 21 |
| Small benchmark fixtures/resource estimates | 29 |

Checks include exact integer extrema, raw floating payload/mask bytes, column
classes/order/dtypes, endian/strided/unaligned storage, units and metadata,
helper invocation counts, callback traces, warnings, chained exceptions,
repeated/colliding key components, duplicate Cartesian row order and input
cleanup. Some tiny cases deliberately lower the dispatch threshold; other
cases exercise the actual threshold. Larger fixtures independently preflight
output cardinality before either implementation runs. Custom test metadata has
deterministic equality/representation; warning text is not normalized away.

The monotone integer encoding and stable-group endpoint argument explain why
unique tuple matching is equivalent under the stated assumptions. They are not
machine-checked proofs of Rust, NumPy, FFI, memory management or arbitrary Python
behavior. The tests empirically validate retained examples against Astropy
7.2.4; they do not exhaust the supported input domain. Concurrent input/metadata
mutation, private canonical-storage alterations, arbitrary global implementation
patches/finalizers, allocation identity and resource-exhaustion equivalence
remain unresolved obligations. A targeted fault-injection regression does not
establish universal monkeypatch transparency.

The base overlay's import/class/storage gaps also remain. Local deep-import
modules expose the existing local hybrid objects, but their module/file metadata
and local classes differ from original Astropy objects. Private serialization
and canonical YAML/ECSV restoration gaps are not repaired here. Rebinding a name
on a forwarding module does not change an original function's global namespace.
Unchanged downstream dependencies continue importing `astropy`; caller-only
rewriting does not redirect those imports. No complete dependent-project recipe
was executed by these join tests.

## Prepared benchmarks; no timing results

Seven cases are wired into the existing paired/randomized A/A/R harness:

- `table_join_multi`: synthetic signed source-ID/band outer join.
- `table_join_multi_u64`: synthetic full-width uint64 ID/band outer join.
- `table_join_multi_eight`: eight mixed integer/Boolean key fields.
- `table_join_multi_named`: signed ID/band keys paired with right-side
  `catalog_id`/`filter`, retaining all original key payloads.
- `table_join_multi_named_u64`: the corresponding full-width uint64 case.
- `ztf_object_join`: original ZTF instrumental-object positions left-joined to
  scalar cadence/instrument metadata selected by `nepochs >= 20`.
- `ztf_object_join_io`: the same object-grain operation including warm local
  scalar reads, validation, selection, table setup and uniqueness preflight in
  every reference, candidate and control call.

Synthetic tiers retain 100,000 / 1,000,000 / 10,000,000 rows **per side**, unique
complete tuples and approximately 50% overlap by logical row IDs. ID generation
uses exact integer operations. Under the prepared 6 GiB estimate budget, the
eight-key super profile explicitly uses 5,000,000 per side (10,000,000 total);
the full 10,000,000-per-side variant retains its resource skip. Linear estimates
guide allocation planning; they are not observed RSS or guarantees. Largest profiles
still require fresh-process resource and correctness admission.

The observed cases project only original `objectid`, `filterid`, `objra`,
`objdec`, `nepochs`, `fieldid` and `rcid` scalar columns from selected whole
Parquet row groups. They retain original dtypes, including float32 positions
with degree units. Actual object/cadence counts replace synthetic tier/row
sizing. No lightcurve lists are decoded, repeated or synthesized; this is an
instrument-object/filter catalog join, not stellar identification or a sky
crossmatch. `nepochs >= 20` is a proposed cadence subset, not official survey
quality policy. Empty/duplicate complete-key benchmark inputs are rejected
before reference joins, bounding output cardinality linearly.

The `numpy_records_searchsorted` control independently matches exact structured
records using union/searchsorted but deliberately shares the Astropy
output-construction facade. It is not an independent table/metadata
implementation. Non-IO fixtures and uniqueness preflight are outside measured
calls; the IO case repeats them in every call. Fixture metadata records numeric
row counts, paired key names/dtypes, observational grain and timing boundary.
Missing-input/resource skips and full input/source/runtime identity checks
remain in the harness. Whole-file hashes run outside sampling and RSS calls;
before/after checks assume a stable file during each call and do not exclude an
adversarial transient ABA replacement.

**No candidate timings or full-survey benchmark run have been performed.** Small
fixture parity and resource-estimate checks establish no speedup, popularity,
downstream coverage or achievement of the original 100×/90% objective.

## Retained test-fixture incident

An initial base-candidate process exited 137 after an ambiguous edge-case key
list permitted a large reference Cartesian result. Kernel OOM attribution was
not established; this is not a numerical parity verdict. Ambiguous/error
fixtures were bounded to at most 16 rows per side, and larger unique fixtures
now preflight their output bound. Historical failure reports remain alongside
the successful runs; raw publication timing reports were not edited or restarted.
