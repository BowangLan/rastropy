# Writing SDSS photometry to FITS

The complete job for **105,783 quasar names** ran **69.23×** as fast
as Astropy. Rust record packing made it **1.24×** as fast as the same
job with Rust lookup and slicing alone.

[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development346/compare.html) ·
[Times and intervals](REPORT.md) · [Method](METHOD.md) · [Parity and limits](PROOF.md)

## Which calls change?

This example uses the current switches for the algorithms measured
here. The [packed row comparison](../development347/README.md) uses
the new default for slicing.

```python
from astropy.table import Table
import rastropy as rt

t = Table.read("photometry.fits")
t.add_index("name")

# Astropy
pos = t.loc_indices[names]
rows = t[pos]
rows.write("original.fits")

# Same calls with Rastropy
with rt.accelerate_index_lookup():
    pos = t.loc_indices[names]
with rt.accelerate_indexed_slicing(records=False):
    rows = t[pos]
with rt.accelerate_fits_tables():
    rows.write("accelerated.fits")
```

Use a text array of target names. The file job includes reading and
index construction afresh on every visit. The scopes are independent.
For a prepared table only the last scope is needed. A script can use
`uv run --locked python -m rastropy --scope fits-tables --audit script.py`.
The audit event is `fits.table_write` with backend `rust` and reason
`fixed`. The broader `accelerate_fits()` scope also includes this writer.

## FITS input through FITS output

<picture>
  <source media="(max-width: 640px)" srcset="job-mobile.svg">
  <img src="job.svg" alt="SDSS FITS input to output. For 10,000 rows 24.52×, 105,783 rows 69.23× and 528,915 rows 13.61× as fast as Astropy.">
</picture>

**Astropy** runs the original calls. **Selection** accelerates name
lookup and row gathering. **Rastropy** adds output packing. Each row
shows median elapsed time. Shorter bars mean less time within that row.
Speedups use the median of 32 within-round ratios from four hosts.

For 105,783 rows, the full job took 1,801.210 ms, 33.339 ms and
27.640 ms respectively. The paired speedup over Astropy was 69.23×
(95% interval 67.95–71.89×). The writer added 1.24× over Selection
(1.20–1.30×). The [earlier lookup experiment](../development345/README.md)
used different machines. Compare methods within a study.

## Output from a prepared table

<picture>
  <source media="(max-width: 640px)" srcset="write-mobile.svg">
  <img src="write.svg" alt="Writing FITS files. For 10,000 rows 1.54×, 105,783 rows 1.81×, 528,915 rows 1.70× and 4,231,320 rows of repeated measurements 2.10× as fast as Astropy.">
</picture>

Astropy normally copies a structured array into a FITS record and
temporarily swaps numeric fields on little-endian systems. Rust packs
the final field bytes directly into private records in small blocks.
Astropy retains file creation, overwrite rules, headers and padding.

The largest output repeats the 528,915 selected rows eight times and
writes **317,355,840 bytes**. Across 24 paired rounds it took **664.034 ms**
with Astropy and **318.054 ms** with Rastropy. This tests output size
only. Repeating measurements adds no new sky coverage.

These results cover ordinary scalar numeric and byte string columns.
Masked, scaled and unit-bearing tables use Astropy. See the
[full conditions](PROOF.md) before applying the timings elsewhere.
No complete catalog case cleared the 100× interval threshold.
These are additional studies on one catalog with no extra votes in
the [ten-project comparison](../../../README.md#how-fast-are-the-ten-projects).
