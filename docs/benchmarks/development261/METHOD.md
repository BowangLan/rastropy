# From Fermi LAT photon events to adaptive tables

This study times three analyses on the public week 448 photon file.
The [Fermi data guide](https://fermi.gsfc.nasa.gov/ssc/data/analysis/documentation/Cicerone/Cicerone_Data/LAT_Data_Columns.html)
describes the event columns. The [Astropy event segmentation API](https://docs.astropy.org/en/stable/api/astropy.stats.bayesian_blocks.html)
and [adaptive histogram guide](https://docs.astropy.org/en/stable/visualization/histogram.html)
motivate the operations. The [statistical model](https://arxiv.org/abs/1207.5578)
selects the number and position of boundaries. This measurement uses
Astropy 7.2.4 with its default event prior throughout.

## Workloads and limits

| Workload | Smoke | Medium | Large | Super |
|---|---:|---:|---:|---:|
| Unbinned arrival times | 512 | 2,048 | 8,192 | 32,768 |
| Adaptive energy histogram | 512 | 2,048 | 8,192 | 32,768 |
| Counts in complete minutes | 16,384 | 131,072 | 1,048,576 | 3,776,789 |

Numbers in the table count real events in file order. The largest minute
case reads the entire file. Both unbinned series stop at 32,768 events
because the stock recurrence makes one pass over all earlier starts
for every distinct coordinate. This requires 536,887,296 candidates
for 32,768 unique times. The minute case has a much smaller search
after aggregation. Report both the event and search sizes.

For time products, find the good time interval containing each event.
Compute seconds after the start of that interval plus the summed lengths
of earlier intervals. Reject overlapping intervals or out-of-interval
events. This excises time gaps. No dead-time, response or source
selection correction is applied. These are exploratory detector count
products, unsuitable for inferring source flux or claiming a flare.

* **Arrival times** fit `bayesian_blocks` on unbinned seconds and
  count events between the selected edges.
* **Energy** calls `astropy.stats.histogram` on the FITS MeV column
  with `bins="blocks"`. Its partition time includes counting. Use
  the returned edge and count arrays directly.
* **Minutes** collect all completed 60-second bins through the last
  event. Retain zero counts. Ignore the incomplete last bin. Fit the
  centers with explicit counts and recalculate counts on the selected
  intervals. Preserve the actual fitted edges for comparison. Extend
  the two extreme edges outward by 30 seconds for the reported table,
  so the widths include the first and last full cells.

All three produce Astropy `QTable` columns for lower edge, upper edge,
count and count per unit width. No rewrite of third-party imports is
needed. The scope wraps the inherited fit method on the original class.
The [proof obligations](PROOF.md) cover supported arguments and limits.

## Clock and checks

The sole primary endpoint is `file_to_table`. The wall clock starts
before entering the scope, opens the uncompressed FITS file through
Astropy with memory mapping, checks units and extracts the event
prefix, prepares the data, selects edges, computes counts, constructs
the table and exits the scope. Each arm checks the pinned column names
and units in the header. Accessing the column-definition object after
loading a FITS record can retain references and trigger copies of other
columns at close. Profiling identified this cost before measurement.
The design uses the same header checks for every arm. The clock includes
file close.

A pre-read for hashing and an identical smoke warmup occur outside
the timed region. This is warm local access. Exclude startup, imports,
download, output digests and materializing unique counts for verification.
The journal includes process CPU nanoseconds and peak process RSS
through the primary time point. RSS includes warmup. The stage durations
exclude scope boundaries. Median stages need not sum to median total.

For each cell, run one stock A and one candidate C comparison before timed
rounds. Require one native dispatch for the candidate, no unexpected
warnings, intact function bindings and original `Events.fit` restoration.
Compare all records to the first A, including exact array byte digests,
dtype, shape, strides and flags for inputs after fitting, output edges
and counts, table class, column names, types, units and data. The
additional [tests](../../../tests/test_event_blocks.py) compare input
mutations on separate original and candidate copies.

Run six balanced rounds ABC, BCA, CAB, CBA, ACB, BAC in fresh processes
one at a time with CPU affinity fixed and thread limits of one. A and B
are independent stock processes that never import Rastropy. C uses
the installed package with dispatch recording off for timing. The
coordinator creates a new journal, flushes and syncs each record, and
stops on a failed check. No automatic retry or outlier exclusion.

The estimator is median(A) divided by median(C). Pair whole rounds and
compute all 6⁶ resamples with replacement using exact multiplicities.
Report linearly interpolated 2.5th and 97.5th percentiles. Repeat for
A/B. A non-smoke cell qualifies only if its primary A/C lower endpoint
is at least 100 and the entire A/B interval lies in [0.95, 1.05].
These are individual, correlated measurements on one host. No cell is
a complete [project workflow](../../workflow-mix.md) or a population weight.

## Run locally

From the checkout root with Linux, taskset, uv and Rust run

```sh
uv sync --locked --python 3.12 --extra benchmark-data
uv run --locked --no-sync python -m benchmarks.photon_blocks fetch
uv run --locked --no-sync python -m benchmarks.photon_blocks run --cpu 1 --tiers smoke --output benchmark-results/blocks-smoke.jsonl
uv run --locked --no-sync python -m benchmarks.photon_blocks run --cpu 1 --output benchmark-results/blocks.jsonl
uv run --locked --no-sync python -m benchmarks.photon_blocks audit --output benchmark-results/blocks.jsonl
```

Use an allowed CPU in place of 1. The [runner](../../../benchmarks/photon_blocks.py)
uses a [SHA-256 pinned file](../../../benchmarks/time_objects.py) of
about 354 MiB. Only `fetch` needs the network after installation. Pass
the same `--cases` and `--tiers` to run and audit when restricting the
workloads. Allow ample time for the quadratic reference.
