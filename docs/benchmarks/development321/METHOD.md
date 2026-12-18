# ZTF DR24 variability selection

Use the [public Npix 558 shard](https://ipac-irsa-ztf.s3.us-east-1.amazonaws.com/ztf/enhanced/dr24/lc/hats/ztf_dr24_lc-hats/dataset/Norder=3/Dir=0/Npix=558/part0.snappy.parquet)
from the [Zwicky Transient Facility](https://irsa.ipac.caltech.edu/Missions/ztf.html).
Verify its SHA-256 before starting. Read the first 22,781, 128,610 and
899,259 source records for medium, large and super. These are nested
prefixes of one sky region. They are the same record counts used in the
[biweight study](../development256/REPORT.md).

Require finite time, magnitude and magnitude uncertainty, positive
uncertainty and zero catalog flags. Keep sources with at least 20 usable
measurements. Represent every rejected visit of a retained source by a
float32 NaN in its original position. Group by object ID, compute the
population standard deviation of magnitude with `np.nanstd` and write
sources with scatter of at least 0.1 mag to ECSV. This is an illustrative
selection threshold without a measurement noise model.

## Timing plan

Use one GitHub Actions runner per size. Pin to the same logical CPU with
single-threaded numerical libraries throughout each job. Use a fresh
interpreter and output directory for each visit. Each arm receives one
traced warmup and twelve untraced visits. Use three balanced four-round
blocks from [the seeded scheduler](../development275/schedule.py).
Every arm occurs once per position and every directed adjacent pair
occurs once per block. Retain all rounds and failures.

* Stock and control use unmodified Astropy in independent processes.
  Neither imports Rastropy.
* Current wraps the original calls with
  `rastropy.accelerate_tables(aggregate=True)`.
* Packed uses the same input reader and arrays. `LightCurves.aggregate`
  avoids expanding repeated identifiers. It changes the API and serves
  only as a comparison.

The full clock starts before entering the scope and ends after file
output and scope exit. It includes the PyArrow read, quality checks,
table construction, grouping, reduction, selection and ECSV writing.
It excludes package imports, downloading, explicit garbage collection
before entry, result verification and file deletion. The callback
clock covers just `groups.aggregate(np.nanstd)` on a prepared table.
In the packed case that clock also includes sorting the source IDs.
Record wall and CPU clocks. Peak RSS covers the whole worker process.

Require matching input and output digests in every visit, including
dtype, row order, metadata, memory layout and ECSV bytes. Compare
the grouped input state for all three original-API arms. Check
restoration and absence of warnings. At warmup compare 129 separately
indexed scalar evaluations per size and arm. Require expected dispatch.

For each timing boundary, estimate the median of within-round wall
time ratios. Use 10,000 paired bootstrap samples with NumPy seed
3212026 and 2.5 and 97.5 percentile endpoints. Require both limits
for stock divided by control within [0.95, 1.05]. Withhold a speedup
claim for an unstable boundary. Call a gain only when the median is
above 1.05 and the lower limit exceeds 1. A 100× result requires a
stable control and lower limit at least 100. Do not pool sizes.
This supplementary survey analysis does not change the ten selected
project votes.

Run [the workflow](../../../.github/workflows/ztf-scatter.yml) or use
its commands in a clean checkout. The [driver](measure.py) takes the
local shard path, tier and output JSON path. The [worker](worker.py)
implements the selection.
