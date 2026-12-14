# Observed ZTF input and benchmark recipes

The ZTF DR24 order-3 pixel 558 shard has been acquired and fully decoded. It
contains **18,700,759 recorded observations** in 899,259 instrumental-object
rows. The proposed quality selection retains **16,417,450 observations** in
853,212 object/filter groups. This page documents input preparation, the four
available benchmark recipes, and a separate float32 correctness audit. It
reports no ZTF speed measurement. The separate
[full public pipeline gate](data-discovery/ztf-public-catalog-gate.json) passed
for all selected measurements, with the
[exact executed reproducer](data-discovery/ztf-public-catalog-gate.py.txt).
Astropy, the candidate and the independent NumPy control matched exactly in
values, float32 bits, metadata and warnings. Candidate grouping and both
photometry columns' median/std reductions used Rust, with no fallback.

## Acquired input and provenance

The input is the main HATS catalog shard, excluding the adjacent margin cache:

```text
https://ipac-irsa-ztf.s3.us-east-1.amazonaws.com/ztf/enhanced/dr24/lc/hats/ztf_dr24_lc-hats/dataset/Norder=3/Dir=0/Npix=558/part0.snappy.parquet
```

| Property | Acquired and verified value |
|---|---|
| Bytes | 247,489,315 |
| Publisher MD5 | `0fbe1310165d5197c9cedb499a02a0e7` |
| Full-file SHA256 | `d062798eacd410cc29b60b172b1f714f78f19d4aa6ccf249f6a52329a577eb30` |
| Requested `If-Match` ETag | `8370bd253cc4eb11939d670d4c7f4c2e-30` |
| Acquisition finished, UTC | 2026-12-06 08:09:02 |
| Full decoded validation | Python 3.12.16, PyArrow 23.0.0, NumPy 2.5.5 |
| File row groups | 7 |

The streamed byte count and publisher MD5 passed before the `.part` file was
renamed. A separate on-disk check matched its MD5, full SHA256 and pinned
footer hash. The multipart ETag is not a whole-file MD5, and no S3 VersionId
was returned. Full SHA256 was checked before and after decoded validation and
each recorded float32 audit. The compact
[acquisition and validation evidence](data-discovery/ztf-acquisition-validation.json)
preserves these stages separately; acquisition's initial “not decoded” status
does not describe the later validation.

The local input is `benchmark-results/inputs/ztf-dr24-npix558.parquet`. Input
data are excluded from repository and distribution artifacts; the benchmark
does not download them. The earlier
[metadata research](ztf-data-research.md) retains primary schema, manifest,
reuse-terms and acknowledgement links. Cite
[ZTF Lightcurves, DOI 10.26131/IRSA598](https://www.ipac.caltech.edu/doi/10.26131/IRSA598)
and follow the linked mission/archive acknowledgement instructions. The
software license is not a license declaration for the survey input.

## Explicit bounded full-input profile

The benchmark runner accepts `--ztf-batch-objects 8192` to bound the number of
whole objects in each public nested-reader batch. The default remains 65,536.
This changes batching, not the selected object rows or observation slots. The
setting reaches preparation, timed catalog I/O and epoch-join I/O, and is
recorded in reports. Scalar-only object joins reject a nondefault value because
they do not use this nested reader.

```sh
uv run --locked --no-sync python -m benchmarks.run \
  --cases ztf_catalog_io --tier medium \
  --ztf-parquet benchmark-results/inputs/ztf-dr24-npix558.parquet \
  --ztf-batch-objects 8192 --repeats 7 --warmups 1 \
  --output benchmark-results/ztf-bounded-full.json
```

The full catalog recipe still materializes its selected table. Smaller decode
batches do not guarantee that a whole catalog calculation fits a given memory
budget; the existing conservative preparation estimate remains in force. The
separate reader-only observed test retains all 899,259 objects and 18,700,759
observation slots, with the same quality and dtype checks as the original test.
A pass for this explicitly named profile does not clear the earlier 384 MiB
resource failure of the original 65,536-object profile and is not a speed
measurement.

## Selection, precision and identity

The proposed candidate predicate is:

```python
isfinite(hmjd) & isfinite(mag) & isfinite(magerr) & (magerr > 0) & (catflags == 0)
```

This is an explicit benchmark selection, not an official survey quality
policy. All raw observations remain available in the original file and reader
batches. The recipe performs no deduplication, padding, replication, magnitude
sentinel substitution or conversion of photometry to float64. In particular,
negative magnitudes are not rejected merely for being negative.

| Decoded property | Whole shard | Whole row groups 0–3 |
|---|---:|---:|
| Original object rows | 899,259 | 524,288 |
| Raw observation slots | 18,700,759 | 10,647,549 |
| Finite time/magnitude/error triplets | 18,700,759 | 10,647,549 |
| Positive magnitude errors | 18,700,759 | 10,647,549 |
| `catflags == 0` / proposed-valid observations | 16,417,450 | 9,277,703 |
| Objects with selected observations | 853,212 | 497,512 |
| Objects without selected observations | 46,047 | 26,776 |

Full validation checked nulls separately from finite values, all five parallel
list offsets/lengths against `nepochs`, exact integer object-ID uniqueness and
recorded dtypes. There were zero nulls in the required scalar, struct, list and
leaf fields. The 899,259 recorded object IDs were unique. Raw lengths ranged
from 1 to 315 observations per object; selected nonempty groups ranged from
1 to 277. Filters 1 and 2 mean g and r. The file contains 182 distinct
`(fieldid, filterid, rcid)` instrument tuples.

An `objectid` denotes an instrumental light curve per filter/field/quadrant,
not a physical star identified across filters. Benchmark keys are
`["objectid", "filterid"]`. The reader also exposes original file object-row
and within-object point ordinals, both 1-based. These are provenance ordinals,
not official exposure IDs; repeated/truncated timestamps do not define
duplicate measurements.

`hmjd` stays float64 and means recorded heliocentric JD minus 2400000.5, in
days; no time scale is inferred. `mag`, `magerr` and `clrcoeff` stay float32;
`catflags` stays int32. The selected benchmark table contains exact int64
`objectid`, int8 `filterid`, and float32 `mag`/`magerr`; both photometry columns
carry unit `mag` and their descriptions. Other raw fields remain in the file
and reader batches.

## Reader bounds and resource preflight

[The optional reader](../benchmarks/ztf.py) requires PyArrow **23.0.0** and a
regular local file. `ztf_layout(path, row_groups=...)` inspects schema/footer
metadata and conservative resource bounds without decoding measurement data.
Its footer/size match is not full-file identity verification; the runner
separately hashes the complete file. Selections must be unique, increasing
whole original row-group indices. An empty reader selection is allowed; a
benchmark with no selected valid observations fails explicitly.

`iter_ztf_batches(..., batch_objects=65536)` retains every raw observation in
bounded batches of whole objects and exposes a separate `valid` array. It
uses `use_threads=False`, `pre_buffer=False`, and no memory mapping. It checks
schema, nulls, parallel offsets, `nepochs`, buffer dtypes and file-stat
stability. Current limits are:

| Limit | Maximum |
|---|---:|
| Local file | 1 GiB |
| Footer metadata | 8 MiB |
| File row groups / object rows | 4,096 / 20,000,000 |
| Objects / observations per selected row group | 1,048,576 / 8,000,000 |
| Declared uncompressed payload per row group | 512 MiB |
| Observations per original object | 4,096 |
| Objects per reader batch | 65,536 |

The reader exposes 49 array bytes per raw observation, before Arrow, temporary
and container storage. Reader bounds do not make the catalog benchmark
streaming: the benchmark materializes all selected rows, and sorting, copies,
parity outputs and native snapshots can coexist. Runner preflight estimates
memory from selected row groups' raw counts and metadata bounds before building
the fixture. Its memory estimate is not a measured peak or an operating-system
memory limit. Large reference catalog runs also require `--allow-expensive`.

## Catalog workloads

The implementations are in [workloads.py](../benchmarks/workloads.py). Each
baseline uses `use_backend("astropy")`; the candidate uses `use_backend("auto")`
on the same local Table API and input recipe. Public dispatch is recorded in
the parity pass so native and delegated work remain distinguishable.

| CLI case | Work inside each timed call | Independent algorithm control |
|---|---|---|
| `ztf_group` | Stable grouping by object/filter; materialize grouped table, group indices and keys | `numpy_lexsort`: stable NumPy lexsort plus reference-compatible table/group construction |
| `ztf_unique` | `unique(..., keys=["objectid", "filterid"])`, retaining the first selected measurement per tuple | `numpy_lexsort`: group with NumPy lexsort and select group starts |
| `ztf_catalog` | Group; aggregate median and population std (`ddof=0`); append `mag_scatter` | `numpy_lexsort_exact_length_pipeline`: NumPy lexsort plus exact-length NumPy axis reductions |
| `ztf_catalog_io` | Warm local Parquet layout/read/decode, validation, quality selection, selected-table construction, then the same catalog pipeline | The same independent pipeline, including the same warm input preparation |
| `ztf_catalog_masked` | Group by object and filter, aggregate median magnitude and uncertainty with real masks | NumPy lexsort, compact valid observations, batch medians by exact valid count |

The [masked catalog case](benchmarks/development212/REPORT.md) materializes
the input before the clock starts. It retains every visit of each original
object row with at least one valid observation and masks failing visits in both
payload columns. The benchmark uses a proposed strict quality rule. The
[IRSA API](https://irsa.ipac.caltech.edu/docs/program_interface/ztf_lightcurve_api.html)
also permits selecting specific flag bits. A group with no valid points has
no scientific summary in this recipe. The library tests that situation
separately against Astropy, including the warning and hidden result bytes.

For the first three cases, Parquet reading, validation, filtering and selected
input-table materialization happen during fixture setup outside timed calls.
The I/O case drops that setup table and repeats preparation inside every
baseline, candidate and control call. Its timed preparation also computes
input metadata/group counts used by the recipe. Neither boundary includes
network acquisition or full-file SHA hashing. The I/O case is a **warm local
file** workload: hashes, setup, parity and warmups have already read the file;
it is not a cold-device measurement.

Catalog median/std aggregation processes both `mag` and `magerr`. The result
retains median photometry and group keys, then attaches only the magnitude
standard deviation as `mag_scatter`. Computation of the uncertainty-column
std is included even though that intermediate column is not retained.

The exact-length control groups equal actual lengths into contiguous matrices
of the original dtype, calls NumPy `median`/`std` along axis 1, and restores
group order. It uses no NaN padding or float64 photometry. It is an independent
algorithm alternative, not an accelerator installed into Astropy. Its grouped
vector control requires finite floating payloads and groups of 1–4,096 rows;
nondefault error settings or unbounded arithmetic use scalar calls to retain
warning behavior. Controls receive their own parity gate. Control comparisons
are descriptive paired comparisons without a separate control/control noise
screen.

## Commands and measurement safeguards

Use the uv environment with the optional data dependency and an optimized
release extension; the runner rejects debug/unoptimized native builds:

```sh
uv sync --extra benchmark-data
```

This command runs all four recipes on the deterministic whole-object subset
with 10,647,549 raw / 9,277,703 selected observations:

```sh
uv run --no-sync python -m benchmarks.run \
  --cases ztf_group ztf_unique ztf_catalog ztf_catalog_io \
  --ztf-parquet benchmark-results/inputs/ztf-dr24-npix558.parquet \
  --ztf-row-groups 0 1 2 3 \
  --tier super --repeats 7 --warmups 1 \
  --allow-expensive --max-memory-mib 6144 --timeout 7200 --memory \
  --output benchmark-results/ztf-first-four.json
```

Omit `--ztf-row-groups 0 1 2 3` to use all seven row groups and all 16,417,450
selected observations. Replace the four-name `--cases` list with any one case
to measure that boundary separately. Tier names and synthetic `--rows` or
cadence overrides do not resize, replicate or replace observed ZTF rows; the
report's `elements` is the actual selected count. The budget and timeout above
are example limits, not guarantees of fit or completion on another machine.
Without `--ztf-parquet`, these cases skip explicitly rather than generate a
synthetic replacement. ZTF and the Sesar archive input are mutually exclusive.

[The runner](../benchmarks/run.py) computes full identities
`{resolved path, bytes, SHA256}` for observed inputs in the coordinator and
passes the expected digest to timing and RSS workers. Each worker rehashes
before fixture setup and after sampling or its RSS call, outside measured
calls. ZTF metadata bounds are checked before full hashing. Stat changes on
the open descriptor or resolved path during hashing reject the input. Source
files and runtime/native identity are also checked before and after; runtime
metadata includes the installed PyArrow version and module path.

This assumes the file remains stable during each workload call. Before/after
identity checks detect changed final content; they do not prove the absence
of a transient change that is restored between checks. Full hashes and setup
are excluded from operation timings and can warm the OS page cache.

Before timing, candidate and controls must match reference values with
`rtol=atol=0`, plus dtype/shape, exact integer identifiers, zero signs, relevant
container/column metadata and warning sequence. This is empirical validation
on the chosen input, not a proof for all inputs. The runner then uses
randomized paired rounds with an additional Astropy A/A call, bootstrap
intervals and a 5% A/A screen. Peak RSS is measured in separate workers and
includes imports/setup; it is not isolated native allocation. No ZTF timing
result is asserted on this page.

## Recorded float32 audit, separate from benchmark timing

The [refined audit](data-discovery/ztf-f32-quiet-audit.json) tested the complete
selected shard on NumPy 2.5.5, buffer size 8,192, default error settings and
release native binary SHA256
`714a38aa07d3b710e44f2860bcfa4c1f097947598ec65cad17adcd0d61533ff5`.
All 14 reader batches were accepted for both payloads and all five operations
`median`, `std`, `var`, `min` and `max`. Across **8,532,120 grouped outputs**,
there were **zero uint32-bit, dtype or shape mismatches** against independent
exact-length, C-order float32 NumPy axis-1 reductions. Inputs were not promoted
or padded. Input payloads/boundaries, full-file input hash, binary and tracked
source hashes remained unchanged.

Another 220 checks compared retained real groups against scalar NumPy and
Astropy `ColumnGroups` aggregation, also with zero bit mismatches or warnings.
Representatives include singleton, lengths 7/8, 127/128/129 and 255/256/257,
maximum length 277, and nearly constant groups. The compact audit retains
original object/point-group identity, input-bit hashes, output bits, per-batch
acceptance, environment and before/after implementation hashes.

The separate [initial eligibility snapshot](data-discovery/ztf-f32-baseline-eligibility.json)
used the earlier conservative binary. It rejected all 14 complete batch
columns for std/var. Of 853,212 groups, 319,815 were singletons; there were no
exactly constant multivisit groups. The old relative-range criterion selected
3,290 multivisit magnitude groups and 2,154 error groups, occurring in every
batch. Those Python classifications did not identify the kernel's internal
first rejection reason. The refined audit supersedes that acceptance result
for its recorded binary and input, while retaining the baseline as historical
evidence.

These are private-kernel calls: they bypass public container/dispatch guards.
They establish exact empirical output parity on this observed selection and
runtime, not universal equivalence, public workflow coverage or a speed claim.

### Archived evidence and replay

The [checksum manifest](data-discovery/ztf-audit-checksums.json) records exact
SHA256 and byte sizes for these evidence files:

| Artifact | SHA256 |
|---|---|
| [Acquisition/decoded validation](data-discovery/ztf-acquisition-validation.json) | `8ddc886285f67c7e7e9ce54fe1d6ec2b017a4fdd381a9673ffbc7fd2ee9aa464` |
| [Refined audit](data-discovery/ztf-f32-quiet-audit.json) | `a2f90883b83bfa5699c1dbfa9bb742e889d4ed1e7f5bd920aae65712a0cec7f7` |
| [Initial eligibility](data-discovery/ztf-f32-baseline-eligibility.json) | `52e0f0537b46602f7bce2d735bd5118ff65175a28621d7645caee45850c581ed` |
| [Exact executed reproducer](data-discovery/ztf-f32-quiet-audit.py.txt) | `c2c8f05a81e132d97ae1366cdf77f9ec8c32082f37c87eb6a4605167271e390a` |

The `.py.txt` file is byte-identical to the executed audit source, archived
without making it active project code. It pins the input and historical
native binary, contains the recorded checkout/input/output paths, and writes
a full proof into ignored `benchmark-results/inputs/`. Exact replay requires
that recorded runtime/binary and checkout location; changing paths or binary
pins creates an adapted audit rather than byte-identical replay. The compact
JSON also records the hashes of the original full local proof records. No
Parquet input or compiled binary is embedded in this evidence.
