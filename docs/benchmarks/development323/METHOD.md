# Measuring decimal sky positions

A ZTF target list stores one right ascension and declination per line.
We export the first 8,192, 65,536 and 262,144 pairs from the
[ZTF DR24 Npix 558 shard](https://ipac-irsa-ztf.s3.us-east-1.amazonaws.com/ztf/enhanced/dr24/lc/hats/ztf_dr24_lc-hats/dataset/Norder=3/Dir=0/Npix=558/part0.snappy.parquet).
We use the original row order and the objra and objdec fields. We print
eight places after the decimal point with a single space between fields.
That precision defines the input format. It adds no information to the
survey's float32 values. The text files are derived products. The driver
checks the SHA-256 of both the shard and each list.

## What each clock covers

* **Constructor** times `SkyCoord(lines, unit="deg")` with a Python list
  in memory. The accelerated call uses an active
  `rastropy.accelerate_angle_parsing()` context. Rust parses both fields
  and Astropy constructs the coordinates.
* **File job** includes ASCII reading, line splitting, context entry and
  exit, the constructor, transformation to Galactic coordinates and
  writing both angles with eight decimal places. The constructor timer
  is nested within the file timer. Local caching is allowed. Download,
  Parquet extraction, preparation, imports, startup, result validation
  and durable storage synchronization are outside.
* **Numeric Astropy** reads the same file with `np.loadtxt` and passes
  two numeric columns to the original constructor. Its whole-job time is
  a separate comparison. This is often the simplest option when choosing
  how to read a strictly numeric file.

Each visit starts a fresh interpreter pinned to one CPU, with one thread
per numeric library. We prime the parser and transformation with 256
unrelated targets. Only the accelerated interpreter imports Rastropy.
One initial round traces dispatch and is excluded from the estimates.
The next 16, 12 and 8 rounds respectively put each of the four arms
in each position equally often. A second copy of stock Astropy is the
control. The [schedule](../development275/schedule.py) fixes the order.

Each visit checks warnings, restoration of class bindings, original
coordinate types, shapes, units, finiteness, all four angle digests
and the complete output file. An accelerated visit must record exactly
one accepted batch. Save wall and process nanoseconds and peak process
RSS. Stop on any disagreement. Keep all measured rounds.

Report median wall times and median within-round speed ratios. Use
10,000 bootstrap resamples of complete rounds with seed 3232026 and
the central 95% percentile interval. Display a speedup only when the
stock/control interval is wholly within 0.95 to 1.05. The 100× threshold
uses the lower endpoint. This experiment contributes no additional
project to the ten-project comparison.

## Reproduce

Run the [read-only benchmark workflow](../../../.github/workflows/ztf-positions.yml)
or follow its commands in a clean checkout with uv, Rust and Linux.
The driver takes a local shard, a size (medium, large or super) and a
JSON output path. Each size can run on a different host. Compare within
a row. A separate untimed check can use all 899,259 rows.
