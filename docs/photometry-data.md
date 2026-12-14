# Observed epoch-photometry input

The benchmark input reader in [benchmarks/photometry.py](../benchmarks/photometry.py)
accepts the observed Table 1 archive from Sesar et al. (2010), *Light Curve
Templates and Galactic Distribution of RR Lyrae Stars from Sloan Digital Sky
Survey Stripe 82*, [ApJ 708, 717–741](https://doi.org/10.1088/0004-637X/708/1/717).
These are repeated measurements of 483 stars. They are distinct from the fitted
templates and generated light curves described in
[gatspy's dataset documentation](https://www.astroml.org/gatspy/datasets/rrlyrae.html).
The reader never downloads data, creates observations or replicates rows to
reach a benchmark tier. Observations are external inputs excluded from the wheel.

## Acquire and identify the original bytes

The [astroML-data mirror](https://github.com/astroML/astroML-data) supplies the
archive used by gatspy's loader. Pin its file revision rather than `main`:

```sh
mkdir -p benchmark-results/inputs
curl --fail --location \
  'https://raw.githubusercontent.com/astroML/astroML-data/b3e2bb5bfd0981a8ce2c14665bc6ffc0eb16ec39/datasets/S82_RRLyr/table1.tar.gz' \
  --output benchmark-results/inputs/sesar2010-table1.tar.gz
uv run python -c 'from pathlib import Path; import hashlib; p = Path("benchmark-results/inputs/sesar2010-table1.tar.gz"); actual = hashlib.sha256(p.read_bytes()).hexdigest(); expected = "f6e767f6b3713f9024e1a33d530cc054f9decb071483ebc794465c478de6c53a"; assert actual == expected, (actual, expected); print(actual)'
```

The expected archive size is **1,221,152 bytes**, file commit
`b3e2bb5bfd0981a8ce2c14665bc6ffc0eb16ec39`, Git blob
`cadd3908b6d1d8742d768be2d43002c9ada7c6ce`, SHA256
`f6e767f6b3713f9024e1a33d530cc054f9decb071483ebc794465c478de6c53a`.
The hash establishes the acquired bytes; it does not establish a data license.
The loader computes the actual hash and records whether it matches this pinned
archive. It also accepts small test archives of the same supported format and
marks them as unpinned; their provenance is not established by the format alone.

## Reader contract and schema

```python
from benchmarks.photometry import load_photometry_archive, photometry_layout

layout = photometry_layout("benchmark-results/inputs/sesar2010-table1.tar.gz")
observations = load_photometry_archive("benchmark-results/inputs/sesar2010-table1.tar.gz")
arrays, metadata = observations.arrays, observations.metadata
g = arrays["valid"] & (arrays["band"] == 1)
g_measurements = {name: column[g] for name, column in arrays.items()}
```

Each regular member `table1/{source_id}.dat` contains numeric rows with exactly
17 fields: RA, Dec, then `(MJD, magnitude, magnitude_error)` for each of `u,g,r,i,z`.
The observed time for each band is read from that band's own column. Each data
row becomes exactly five output slots, in member order, original data-row order,
then band order. Source IDs come directly from decimal filenames through integer
parsing; they never pass through floating point. Duplicate numeric IDs, including
alternate filenames with leading zeros, are rejected. The reader does not sort
or deduplicate observations.

| Array | dtype | Meaning / unit |
|---|---|---|
| `source_id` | int64 | Paper's original RR Lyrae ID; not a Gaia ID or an asserted SDSS objID |
| `source_row` | int32 | One-based original data-row ordinal, before filtering; comments/blank lines do not count |
| `band` | uint8 | `0=u`, `1=g`, `2=r`, `3=i`, `4=z` |
| `mjd` | float64 | Recorded per-band modified Julian date, day |
| `magnitude` | float64 | Recorded magnitude, mag; uncorrected for interstellar extinction |
| `magnitude_error` | float64 | Recorded uncertainty, mag |
| `valid` | bool | Measurement-selection flag described below |
| `ra`, `dec` | float64 | Original median J2000 equatorial coordinates repeated for each band, degree |

All arrays are one-dimensional ordinary NumPy arrays. Units are explicit
metadata, not inferred Quantity columns. The source table does not specify a
time scale in its column description, so the reader does not silently label MJD
as UTC, TDB or TCB. It does not convert magnitudes into invented physical fluxes.

The exact selection predicate is finite `mjd`, `magnitude` and `magnitude_error`,
with `magnitude_error > 0` and `magnitude != -99.99`. Negative and zero magnitudes
can be legitimate and remain valid. Coordinates do not enter this photometry
predicate. The raw arrays retain every slot and original flag, including
unreliable or non-finite measurements. In the pinned archive, the unreliable
`-99.99` magnitudes often still have positive uncertainties; checking uncertainty
alone would admit bad photometry. Other formats or sentinel conventions require
their own loader, rather than an undocumented extension of this rule.

There is **no official exposure or transit ID** in this archive.
`(source_id, source_row, band)` is an explicit provenance key. The pinned data
contain eight repeated valid `(source_id, band, mjd)` keys, so timestamps are
insufficient identifiers and are not deduplicated.

`metadata` is JSON-safe and includes the actual SHA256, pinned-reference
provenance, the layout, schema and units, band mapping, row-key semantics and
summary counts. `reference_provenance` identifies the reference dataset; only
`matches_pinned_archive=True` confirms those bytes. The raw arrays are a bounded
byte snapshot of the supplied file, so their hash and parsed values refer to the
same snapshot.

## Observed counts and meaningful grouping

These counts were validated against the pinned bytes. They are empirical
properties of that archive, not a proof that arbitrary inputs represent the
same observations.

| Quantity | Count |
|---|---:|
| Sources | 483 |
| Original numeric rows | 28,449 |
| Raw five-band slots, including flagged measurements | 142,245 |
| Valid measurements | 136,196 |
| Invalid measurements, all magnitude sentinel slots in these bytes | 6,049 |
| Valid u / g / r / i / z measurements | 26,906 / 27,161 / 27,607 / 27,463 / 27,059 |
| Original rows per source | 17–136 |
| Valid g measurements per source | 16–128 |
| Maximum valid observations per source/band | 132 |
| Valid observations per source across all bands | 78–645 |
| Data member bytes, excluding tar headers and README | 4,218,984 |

The raw NumPy arrays occupy 54 bytes per slot, including coordinates, or
7,681,230 bytes for this input, before container overhead. Verbose text exports
can be larger. The original archive and arrays both fit a 10 MB candidate budget;
this does not make the input a large or super-large observational dataset.

For a g-band benchmark, select `valid & (band == 1)` and group by `source_id`.
For an all-band benchmark, select `valid` and group by **both `source_id` and
`band`**, yielding 2,415 physical source-band groups. A pooled ugriz magnitude
mean or scatter is not a single-band light-curve statistic. Do not relabel
magnitudes as flux or mix the bands to increase rows per group. Preserve exact
IDs, raw row keys, uncertainties and validity when computing per-source
summaries or joining them back to observations. Inputs must not be repeated to
match a generated tier's row count.

Table grouping and reduction timings should state whether filtering, table
construction and grouping are included. Archive I/O and parsing occur in fixture
setup for algorithm measurements. Ordinary float columns with separate units
metadata and QTable Quantity columns have different dispatch contracts; a
reference-delegated Quantity reduction must not be reported as native work.

## Resource and malformed-input boundaries

`photometry_layout(path)` streams tar headers without parsing numeric rows or
allocating observation arrays. Traversing a gzip archive still requires reading
and decompressing preceding payload bytes. It returns on-disk bytes, declared
member/data bytes, source/member counts, an original-data-row upper bound and a
five-band-slot upper bound. A valid 17-field numeric row needs at least 33 bytes
(17 one-byte values and 16 separators), even without a final newline. Summing
`member_size // 33` over source files therefore bounds data rows conservatively;
the slot bound is five times that total. Comments and longer real values make
the bound looser. Layout inspection does not certify numeric row contents: full
loading validates those before a workload can run.

The supported archive limits are 64 MiB on disk, 64 MiB of streamed decompressed
bytes including tar headers/extended metadata, 4,096 logical members and 8,192
bytes per input line. Each source file must contain at least one data row. Only
the `table1` directory, optional `table1/0README` and decimal `.dat` members are
accepted. Members must be regular files; links, device/FIFO entries, unsafe
paths, unexpected files, duplicate source IDs, IDs outside int64, empty data,
incorrect field counts and malformed numbers raise `ValueError`. Decompression
and extended metadata are bounded before a large tar payload can be passed to
the parser. The reader calls `extractfile` only and never extracts paths to disk.

The layout's `array_bytes_per_slot=54` describes final array storage, **not total
peak loader memory**. Resource estimates must also allow for the bounded
compressed snapshot, parsing lists, per-member matrices, concatenation, table
copies and the eventual workload. A resource gate must run before loading and
must not treat a compressed file's small size as an upper bound on working memory.

## Attribution and unresolved reuse terms

Cite the Sesar et al. (2010) paper, retain the original dataset URL and pinned
revision/hash, and use the appropriate
[SDSS-I/II acknowledgement](https://classic.sdss.org/collaboration/credits.php).
The current [SDSS collaboration policy](https://www.sdss.org/collaboration/)
describes released public data as public domain. The historical
[DR7 credits page](https://sdss2.org/dr7/coverage/credits.php) retains a
commercial-use restriction. The astroML-data mirror did not supply an explicit
dataset license in its root README or this archive's README, and its GitHub
repository license metadata was null when researched. These statements do not
resolve the status of the mirrored value-added archive. No SPDX, CC or BSD data
license is assigned here; the library's software license does not cover these
observations. Keeping the data external preserves that distinction.

## Validation and remaining obligations

[tests/test_photometry_inputs.py](../tests/test_photometry_inputs.py) uses small
toy archives to verify exact IDs above `2**53`, dtypes/shapes, individual band
times, preservation of duplicate timestamps and all invalid slots, legitimate
negative magnitudes, malformed rows, path/link rejection without filesystem
writes, and byte/member/line limits including extended tar metadata. A local
optional test verifies the pinned archive counts if the external file exists;
CI never downloads it. This validates reader behavior on the tested cases; it
is not a formal proof over every tar/gzip implementation or input.

The **30 passing workload integration tests** in
[tests/test_photometry_benchmarks.py](../tests/test_photometry_benchmarks.py)
check the g/all selections, magnitude units, exact source IDs, separate
source-band groups, all six grouped reducers against the reference, empty-valid
selection failures, incompatible generated-ID/masked cases, resource estimates
and CLI propagation to ordinary and memory workers. Guarded tests request
`super`/`huge` tiers and `rows=10**12` while forbidding synthetic RNG calls and
large row allocations: the observed fixture still uses its actual records.
Repeated reference, candidate and control calls work after the loader is
replaced with a failure, verifying that archive parsing occurs only in setup.
These tests use small toy archives; pinned observational counts are checked by
the separate optional reader test above.

Run the g-band or all-band workloads with the acquired local archive:

```sh
uv run python -m benchmarks.run \
  --cases epoch_catalog grouped_median grouped_std \
  --tier medium --repeats 7 --warmups 1 --memory \
  --photometry-archive benchmark-results/inputs/sesar2010-table1.tar.gz \
  --photometry-band g \
  --output benchmark-results/photometry-g.json

uv run python -m benchmarks.run \
  --cases epoch_catalog grouped_median grouped_std \
  --tier medium --repeats 7 --warmups 1 --memory \
  --photometry-archive benchmark-results/inputs/sesar2010-table1.tar.gz \
  --photometry-band all \
  --output benchmark-results/photometry-all.json
```

The tier labels do not resize observed inputs. These commands select 27,161
measurements in 483 g-band source groups or 136,196 measurements in 2,415
source-band groups from the pinned archive. Archive inspection, loading,
validity/band filtering and input-table construction happen before timed calls.
For standalone `grouped_*` cases, grouping also happens during setup: timed
calls aggregate the already grouped magnitude and magnitude-error columns.
For `epoch_catalog`, timed calls include grouping, median and standard-deviation
aggregation, and adding the `magnitude_scatter` column. The common input table
and provenance metadata are shared by the reference and candidate. Any
alternative algorithm controls use the same selected measurements and grouping
contract.

The runner compares values, shapes, dtypes, units, metadata and warnings before
collecting timing samples, captures candidate dispatch, and applies the normal
resource gate before fixture loading. Separate memory workers report process
peaks including setup and imports; their memory boundary is broader than the
algorithm timing boundary. A test pass alone does not establish a speedup or
native dispatch on the complete scientific input.

## Measured outcomes on pinned observations

The completed [g-band report](benchmarks/reductions/observed_photometry_g.json)
uses 27,161 measurements in 483 groups; the
[all-band report](benchmarks/reductions/observed_photometry_all.json) uses 136,196
measurements in 2,415 source-band groups. Both identify the pinned archive hash
above and use Rastropy 0.4.0 with Astropy 7.2.4, seven samples, one warmup and CPU
affinity `[1]`. All six cases passed their input-specific parity gates with no
warnings: median reductions matched exactly; standard deviations and the
pipeline used `rtol=atol=2e-12`. This is empirical validation on these observations.

The following are medians from the archived samples. Ratios remain descriptive
when the harness verdict is inconclusive.

| View / workload | Astropy (ms) | Rastropy (ms) | Median ratio | A/A ratio | Verdict |
|---|---:|---:|---:|---:|---|
| g / grouping + median + scatter | 204.076 | 4.608 | 44.287× | 0.9250 | Inconclusive |
| g / already-grouped median | 115.870 | 1.874 | 61.845× | 1.0041 | Faster |
| g / already-grouped standard deviation | 97.497 | 1.558 | 62.562× | 1.0444 | Faster |
| all / grouping + median + scatter | 1,458.111 | 406.441 | 3.588× | 1.0108 | Faster |
| all / already-grouped median | 597.359 | 5.321 | 112.260× | 0.9885 | Faster |
| all / already-grouped standard deviation | 505.217 | 3.299 | 153.152× | 1.0513 | Inconclusive |

The A/A ratio compares the reference median with an independently sampled
reference control. The harness requires it to be within 5% of one. The g-band
pipeline and all-band standard deviation fail that screen, so their large
ratios do not receive a faster verdict. The raw reports retain bootstrap
intervals, every sample, dispatch and separate memory measurements rather than
discarding those inconclusive cases.

Dispatch records show Rust grouping and reductions in the g-band pipeline.
The all-band pipeline delegates its two-key `(source_id, band)` grouping to
Astropy while its median and standard-deviation reductions use Rust. That
pipeline takes **0.406 s versus 1.458 s** for the reference even though its
already-grouped reductions each take only a few milliseconds. Reference
multi-key grouping is therefore the next observed pipeline bottleneck. This
interpretation combines dispatch and separate workload timings; the reports
do not isolate a measured duration for the grouping stage itself. A 112×
already-grouped median result does not imply a 112× complete photometry pipeline.

An acquired RR Lyrae sample does not establish a representative astronomy
workflow denominator or a general 100× performance claim. Gaia DR3 with genuine
transit IDs and linear fluxes remains a useful separate future fixture; it must
be acquired and validated independently rather than simulated from these rows.
