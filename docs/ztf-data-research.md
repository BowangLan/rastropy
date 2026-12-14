# Candidate large observed photometry: ZTF DR24

This is the **historical metadata-only research snapshot from 2026-12-06**.
Its acquisition-pending and validation-unknown statements below describe that
earlier stage and are preserved as historical evidence. Pixel 558 has since
been acquired, fully decoded and audited; see the current
[ZTF input, workload recipes and float32 audit](ztf-benchmarks.md) and its
linked acquisition/validation evidence. The historical body below is not the
current acquisition or benchmark status.

## Concrete candidate and verification status

The primary candidate is the main HATS catalog's order-3 pixel 558 shard:

```
https://ipac-irsa-ztf.s3.us-east-1.amazonaws.com/ztf/enhanced/dr24/lc/hats/ztf_dr24_lc-hats/dataset/Norder=3/Dir=0/Npix=558/part0.snappy.parquet
```

The second independently inspected candidate is pixel 385 in the same directory:

```
https://ipac-irsa-ztf.s3.us-east-1.amazonaws.com/ztf/enhanced/dr24/lc/hats/ztf_dr24_lc-hats/dataset/Norder=3/Dir=0/Npix=385/part0.snappy.parquet
```

| Metadata property | Pixel 558 | Pixel 385 |
|---|---:|---:|
| File bytes, confirmed by HTTP HEAD and Content-Range | 247,489,315 | 380,230,998 |
| Object rows in Parquet footer | 899,259 | 835,427 |
| Raw nested observation elements | 18,700,759 | 33,926,880 |
| Row groups | 7 | 7 |
| Declared epochs per object, min–max | 1–315 | 1–191 |
| Filter IDs present, from statistics | 1–2 (g, r) | 1–2 (g, r) |
| Footer metadata bytes, excluding final eight bytes | 15,042 | 15,056 |
| Object last modified (UTC, 2026-05-19) | 23:46:15 | 23:45:36 |

The row counts above are **object rows**, not measurements. Observation counts
were derived by summing the Parquet column-chunk `num_values` for
`lightcurve.hmjd.list.element` over all row groups. The magnitude, uncertainty,
color-coefficient and quality-flag leaves report the same element counts; their
reported null counts are zero. Object counts also match the publisher's
[line-count manifest](https://ipac-irsa-ztf.s3.us-east-1.amazonaws.com/ztf/enhanced/dr24/lc/hats/ztf_dr24_lc-hats/linecounts.txt).
These are verified **footer/manifest properties**, not independently decoded
data validation. Zero null counts do not prove finite values, correct list
alignment, good photometric quality, or unique object IDs.

Successful anonymous HEAD requests returned HTTP 200; suffix Range requests
returned HTTP 206 and the expected Parquet footer magic. Approximately 0.25 MB
of listings, schemas, checksum-manifest prefixes and footer bytes were retrieved
on CPU 0. No data pages, dependency installations, builds or tests were involved.
The older IRSA field-directory URL in the DR24 release notes returned HTTP 404
in this check; the concrete S3 objects above were accessible.

## Checksum and version pinning

The publisher's [MD5 manifest](https://ipac-irsa-ztf.s3.us-east-1.amazonaws.com/ztf/enhanced/dr24/lc/hats/ztf_dr24_lc-hats/md5sums.txt)
contains these exact file entries:

| Shard | Publisher MD5 | S3 ETag |
|---|---|---|
| Pixel 558 | `0fbe1310165d5197c9cedb499a02a0e7` | `8370bd253cc4eb11939d670d4c7f4c2e-30` |
| Pixel 385 | `0f802cb3e3ec1ef8fbc5c931f419a5d9` | `e8bcf5cf61d886730f760b928c29a9fd-46` |

HEAD with checksum mode enabled returned composite CRC32 checksums
`FPtApA==-30` and `1Dc9Rg==-46`, respectively. These multipart ETags are **not
whole-file MD5s**. Neither object returned `x-amz-version-id`, so no immutable
S3 VersionId URL has been verified. A release-named path is not by itself an
immutable-byte guarantee.

At acquisition, use `If-Match` with the recorded ETag, require the exact byte
count, verify the publisher MD5, and compute and preserve a full-file SHA256.
Keep the manifest bytes and acquisition date with the input. Full-body checksum
verification and a full-file SHA256 remain **pending**; the small footer hashes
in the research evidence must not be substituted for them.

## Schema and observation identity

The primary [plain-text schema](https://ipac-irsa-ztf.s3.us-east-1.amazonaws.com/ztf/enhanced/dr24/lc/hats/ztf_dr24_lc-hats/schema.txt)
and [IRSA light-curve tutorial](https://caltech-ipac.github.io/irsa-tutorials/ztf-lightcurves/)
describe one row per ZTF object with parallel nested measurement lists:

| Field | Recorded type | Meaning |
|---|---|---|
| `objectid` | int64 | ZTF object identifier; matches `oid` in the Objects Table |
| `filterid` | int8 | `1=g`, `2=r`, `3=i`; these two shards contain g/r |
| `fieldid`, `rcid` | int16, int8 | Survey field and readout-channel identifiers |
| `objra`, `objdec` | float32 | Reference-catalog position, degree |
| `nepochs` | int64 | Released observation count for that object row |
| `lightcurve.hmjd` | list of float64 | Heliocentric JD minus 2400000.5, day; truncated to five decimals |
| `lightcurve.mag` | list of float32 | Calibrated AB magnitude using the stated zero-color convention |
| `lightcurve.magerr` | list of float32 | Recorded magnitude uncertainty, mag |
| `lightcurve.clrcoeff` | list of float32 | Photometric color coefficient |
| `lightcurve.catflags` | list of int32 | Photometric/image quality bit mask |

HEALPix and partition columns are spatial organization metadata. Read only the
main `ztf_dr24_lc-hats` catalog; the adjacent margin cache repeats boundary data
for cross-matching and must not be concatenated as extra observations.

Object IDs identify instrumental light curves defined per **filter, field and
quadrant**. A single astrophysical star can therefore have several object IDs.
No common physical source identity across filters is asserted here, and no
arithmetic manipulation of object IDs should invent one. Grouping by
`objectid` preserves the documented light-curve identity; retaining `filterid`
keeps the band interpretation explicit.

This bulk schema has no official exposure/transit ID. Retain an object's
original nested-element ordinal as a provenance key alongside its time; do not
claim it is an archive exposure ID or deduplicate on truncated HMJD. Preserve
float64 times and the recorded float32 photometry. Do not label HMJD as ordinary
MJD or invent an unspecified time scale.

All raw quality flags must remain available. The schema identifies bit 15
(`32768`) with cloud/moon-affected observations, but a future quality-selection
policy must be stated and applied identically to both benchmark implementations.
The usable count after quality/finite/error filtering remains **unknown**. In
particular, Parquet null statistics do not detect every NaN or infinity.

## Whole-object subset near ten million measurements

Pixel 558's first four complete row groups, numbered **0–3**, contain:

| Row group | Object rows | Recorded observation elements |
|---|---:|---:|
| 0 | 131,072 | 2,483,883 |
| 1 | 131,072 | 2,946,677 |
| 2 | 131,072 | 2,770,964 |
| 3 | 131,072 | 2,446,025 |
| Total | 524,288 | 10,647,549 |

Reading those complete object rows gives a deterministic approximately
10-million-measurement candidate without cutting individual light curves,
padding observations, or replicating rows. Pin the full input hash and selection
`row_groups=[0,1,2,3]`; verify decoded list lengths, each `nepochs`, identifiers,
units, quality counts and final row counts before accepting a fixture. A
future loader should enforce resource limits before flattening, retain original
ordinals through filtering, and record actual selected sizes rather than
resizing observations to a synthetic tier.

The 247 MB file size does not bound working memory: decoded nested arrays,
flattened identifiers, filtering, sorting, table copies and parity outputs can
coexist. The raw maximum 315 epochs is compatible with the current grouped
reduction size limit, but this alone does not establish native dispatch or
behavioral parity for a future ZTF workflow. No performance outcome is claimed.

## Reuse terms and citation

The [ZTF AWS registry entry](https://registry.opendata.aws/ztf/) links its license
to [IRSA's data-use terms](https://irsa.ipac.caltech.edu/data_use_terms.html),
updated 2026-11-23. Those terms place public data under **CC0**, allow commercial
and noncommercial reuse, and request appropriate archive/mission credit. The
listed differently licensed exceptions are Euclid and Digital Sky Survey; ZTF
is not listed among them. Preserve this linked rights evidence when acquiring
the public ZTF data rather than applying a software license to it.

Cite [ZTF Lightcurves, DOI 10.26131/IRSA598](https://www.ipac.caltech.edu/doi/10.26131/IRSA598),
follow the [ZTF mission acknowledgement](https://irsa.ipac.caltech.edu/Missions/ztf.html)
and [IRSA acknowledgement](https://irsa.ipac.caltech.edu/ack.html), and include
the AWS access citation requested by the registry. The
[collection README](https://ipac-irsa-ztf.s3.us-east-1.amazonaws.com/ztf/enhanced/dr24/lc/hats/README.txt)
identifies this as IRSA's enhanced DR24 product. The main catalog properties
report 5,401,134,101 **object rows**; that number must not be relabeled as a count
of raw epoch measurements.

## Local metadata evidence for the next phase

The [compact shard metadata](data-discovery/ztf-shard-metadata.json) is retained
in this repository. It records object/observation counts, bytes, publisher MD5,
ETag/HEAD checks, footer hashes and column statistics. Additional raw evidence
from the read-only research remains in these temporary files:

- `/tmp/rastropy-ztf-verified-shards.json`: compact shard counts, sizes,
  publisher checksums, HEAD/range headers, footer hashes and column statistics.
- `/tmp/rastropy-ztf-parquet-footer-analysis.json`: per-row-group footer counts
  and statistics for both candidates.
- `/tmp/rastropy-ztf-footer-558.bin` and `...-385.bin`: fetched footer metadata
  plus the final length/magic bytes, not full Parquet files.
- `/tmp/rastropy-ztf-schema.bin`, `...-properties.bin`, `...-md5sums.bin` and
  `...-linecounts.bin`: small primary metadata or manifest prefixes.

Archive the raw footer captures with the complete acquisition record in the
future phase. This research note establishes an accessible, pinnable
large-data candidate; it does not replace full acquisition, decoded validation,
Astropy differential tests, resource checks or measurements.
