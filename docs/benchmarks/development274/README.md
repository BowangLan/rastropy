# Masked photometry from a ZTF Parquet file

**159.21 s to 1.26 s with the same input loader** on 2,483,883 visits.
That is a 126.17× ratio of medians with a paired 95% interval of
119.38–133.14×. Both stock programs used the same six-field PyArrow
projection as the primary accelerated program. Enabling a scoped
implementation of the original Astropy calls was the only application
change in that comparison.

[Complete results](REPORT.md) · [Interactive comparison](results.html) ·
[Predeclared procedure](METHOD.md) · [Correctness and limits](PROOF.md)

## What ran

The [driver](../../../benchmarks/quality_catalog.py) includes reading,
quality masking, construction of the original Astropy table, grouping,
three estimates of scatter, selection and scope entry and exit. Files
were warm in local storage. Interpreter launch, initial imports, download
and auditing are outside the clock. Every worker used a fresh process on
logical CPU 1 on the same shared Linux x86-64 host reporting AMD EPYC.
The [plan](jobs/plan.json) records the input, source and native hashes,
versions, seed and measured [revision](https://github.com/BowangLan/rastropy/commit/441f58024d1ed2c64caf64148c6748b6a87c786c).
The release wheel SHA-256 was
`e3b479bae8834ddab74cf12cf997913a28acecad478918ef9c5fc90fd7017f54`.

For each retained record the program keeps the rejected magnitudes
hidden in their original slots. Of 2,065,706 retained slots in the
largest prefix, 388,118 are masked. The [same selection](../../../benchmarks/masked_visits.py)
kept 14,367 of 28,577 groups in every arm. Both the clipped and robust
scatter had to reach 0.10 mag and the raw standard deviation could be
at most twice the clipped scatter. These thresholds illustrate a
computational workload. No astrophysical interpretation was tested.

* **A/C, same loader.** The independent A/B stock interval of
  0.9694–1.0283 passed the control requirement for this size. The
  standard deviation, robust scatter and sigma-clipping calls together
  took a median 156.92 s with stock Astropy and 0.132 s with the scope.
  Scoped loading and entering the scope cost 0.748 s and 0.341 s,
  respectively. Stage medians need not sum to the elapsed median.
* **A/D, new loader.** Using `read_lightcurves(masked=True)` as well
  took 0.707 s for the complete task, or 225.13× [203.09, 252.32].
  This requires an explicit change to the reader. The measured
  advantage over the scoped program alone was 1.78× [1.61, 2.03].
  Peak worker RSS reached 364 MiB in A, 315 MiB in C and 161 MiB in D.
* **Smaller prefixes.** Medium and large are inconclusive. The
  repeated-stock intervals exceeded the tolerance. Even the observed
  medians fall short of 100×. Setup was about 0.30 s in both accelerated
  programs. A small input can spend most of its time entering the scope.
  Measurements used `-B` and include first-use imports, source checks
  and binding checks during entry.

The 156 observations comprise 144 scored measurements and 12 unscored
warmups. All matched the earlier stock digests, including intermediate
tables, hidden data, masks, group indices, keys, summaries and selections.
There were no warnings. The [prior study](../development273/README.md)
used a different input preparation. Do not combine timings across
studies. All three sizes here are overlapping prefixes in one sky pixel.
This is supplemental evidence for one composed analysis. It adds no
votes to the [ten-project comparison](../../workflow-mix.md).

## Separate real-data parity checks

**Revision boundary.** Timing finished before the
[batching change](https://github.com/BowangLan/rastropy/commit/f77fed0aaa0e589771fb58b4e50ca91bb52f5c7a).
The original masked reducer delegates above ten million input rows.
The first untimed full-tile attempt was stopped because this meant it
could not pass the required native dispatch check. The later revision
keeps the Rust snapshot limit and splits the work between complete
groups. Only the Python grouping and scope modules changed among the
recorded library sources. The native hash is identical. All timed
inputs were below the limit. No speed estimate here is for the later
revision or for a full tile.

The [five-file audit](regions.py) processed all 35 row groups in the
five order-3 partitions listed in the [manifest](../development249/raw/shards.json).
Of 141,402,787 visits in 4,339,839 records, 117,054,798 visits passed
the quality predicate. The 20-visit requirement kept 1,447,399 records
and 128,068,923 visit slots including 21,780,918 hidden magnitudes.
Every retained slot matched an independent Arrow computation. All 135
grouping comparisons with Astropy passed in batches of up to 32,768
input records. There is no grouping across batches in this audit.

| Pixel | Eligible records | Retained slots | Masked | Grouping checks |
|---|---:|---:|---:|---:|
| 385 | 355,685 | 31,695,096 | 5,320,346 | 26 |
| 386 | 337,558 | 31,557,814 | 6,166,557 | 25 |
| 557 | 220,831 | 16,619,756 | 2,020,307 | 31 |
| 558 | 195,600 | 15,944,659 | 1,994,075 | 28 |
| 605 | 337,725 | 32,251,598 | 6,279,633 | 25 |

The [records](regions.json) count per-file records without identifying
objects across files. Raw and valid counts agree with the
[earlier survey](../development249/METRICS.md), whose 100-visit cut
changes all quantities downstream of the eligibility test.

The [complete-tile check](whole.py) runs the [Parquet example](../../../examples/ztf_catalog.py)
once for the whole file. It also writes the retained visits in the 14
original batch sizes through FITS and recomputes the catalog in that
representation. Each batch must match its [archived independent Astropy digest](../development273/stock.json).
The comparator matches every ID and all five columns in the single
catalog against those batches, including types, masks, units and
numeric bytes after aligning byte order. No ID may be duplicated or
omitted. The [record](whole.json) covers all 195,600 eligible objects
in pixel 558. These checks are untimed. The example returns every
eligible object with explicit units. The timed workload uses a further
selection and Astropy's original unpacking behavior.

## Verify from a checkout

The [medium](jobs/medium.jsonl), [large](jobs/large.jsonl) and
[super](jobs/super.jsonl) logs include the unscored rounds. The
following checks need the locked project and Node.js. They work
without any Parquet files.

```sh
study=docs/benchmarks/development274
export PYTHONPATH="$PWD"
(cd "$study/jobs" && sha256sum -c SHA256SUMS)
uv run --no-sync --locked python "$study/report.py" | cmp - "$study/REPORT.md"
uv run --no-sync --locked python "$study/verify_catalog.py"
node "$study/check_chart.mjs"
```

The [verifier](verify_catalog.py) cross-checks the archived counts,
release and script identities and the earlier stock digests. These
checks detect drift and internal inconsistencies. They cannot establish
how a worker was run. To repeat timing follow the [method](METHOD.md#replay)
and summarize new observations with
`uv run --locked --no-sync python "$study/report.py" --jobs "$d/jobs"`
with the repository on `PYTHONPATH`.

For the separate comparisons use the release installation from that
method. Download the five files listed in the [manifest](../development249/raw/shards.json)
under their listed filenames into one folder. The files total
1,668,366,536 bytes. The checks expect the recorded Arrow layout,
native dispatch, Python and library versions. Keep assertions enabled.

```sh
folder=/path/to/downloaded/files
export PYTHONPATH="$d/install:$PWD"
uv run --locked --no-sync python -B "$study/regions.py" "$folder" > "$d/regions.json"
uv run --locked --no-sync python -B "$study/whole.py" \
    "$folder/ztf-dr24-npix558.parquet" > "$d/whole.json"
```

A new build can change the binary hash. Compare scientific fields
and dispatch separately from host and artifact identity. See the
[proof notes](PROOF.md) for the exact scope of the solver and tests.
