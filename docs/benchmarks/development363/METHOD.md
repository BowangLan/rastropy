# From geographic coordinates to Earth-fixed positions

[Input manifest](inputs.json) · [Preflight rows](reference.jsonl) ·
[Full file fingerprints](expected.json) · [Public contract](PROOF.md) ·
[Schedule](study.py) · [Runner](run.py) · [Checks](outcomes.py)

## Questions

How much does Rust change the elapsed time of the original
`EarthLocation.from_geodetic` call and the elapsed time of a real
file job that uses it? Measure the **file job first** as the primary
outcome for each workload. Report the method clocks separately. Use the
same user program, data, conversions and file format on every path.

The sites example also asks a different question. How much time can a
caller save by asking Astropy once for a vector of positions instead of
building 113 locations individually? That comparison changes representation.
It excludes constructing the original registry and gives no credit to Rust.

## Original files

| Input | Rows | Source file size¹ | Rounds |
|---|---:|---:|---:|
| [Astropy site registry](https://raw.githubusercontent.com/astropy/astropy-data/268364ef8954367a4d3defadd6bf5fc8b1445542/coordinates/sites.json) | 113 | 54,403 | 48 |
| [Week 510, standard cadence](https://heasarc.gsfc.nasa.gov/FTP/fermi/data/lat/weekly/spacecraft/lat_spacecraft_weekly_w510_p310_v001.fits) | 17,061 | 2,816,640 | 48 |
| [Week 500, one second](https://heasarc.gsfc.nasa.gov/FTP/fermi/data/lat/weekly/1s_spacecraft/lat_1sec_spacecraft_weekly_w500_p310_v001.fits) | 509,780 | 83,623,680 | 36 |
| [Weeks 500–503](https://heasarc.gsfc.nasa.gov/FTP/fermi/data/lat/weekly/1s_spacecraft/) | 2,042,312 | 335,016,000 | 24 |
| [Weeks 500–507](https://heasarc.gsfc.nasa.gov/FTP/fermi/data/lat/weekly/1s_spacecraft/) | 4,076,144 | 668,640,960 | 24 |

¹ Total on-disk size. The reader maps the FITS files and uses selected
fields. Physical device reads depend on the operating system's cache.

Each tier uses whole files. No replication or interpolation. The longer
tracks include the shorter one-second samples, so these workloads are
correlated. The standard file covers a different week. Treat the five
tasks individually. The measurement is conditional on the stated machine
and environment, with no inference of how often astronomers use the method.

### Observatories

The [file job](../../../examples/observatory_sites.py) parses the registry
JSON in insertion order, runs Astropy's [SiteRegistry.from_json](https://github.com/astropy/astropy/blob/v7.2.4/astropy/coordinates/sites.py#L107-L129),
retrieves each primary code and exports code, name and three metre columns
to ECSV. Include the original 113 scalar conversions, unit parsing, alias
management, metadata, table construction and writing. The registry clock
is nested in the job. Importing `astropy.coordinates.sites` beforehand
places construction of the built-in Greenwich location outside both clocks.
An audited CLI launch may include that additional conversion.

Two isolated clocks follow the job, both with already prepared degree
and metre quantities. One creates and retains all 113 independent scalar
locations in a list. The other runs the same 113-element vector call
31 times, retaining all 31 results to check each one. Divide that elapsed
time by 31 to report the cost of **one batch**. Neither clock includes
scope entry, closing the scope or preparing inputs. Each returns all the
position values. Only the registry retains the site names and aliases.

### Fermi LAT

The [file job](../../../examples/fermi_earth.py) opens each FT2 file with
memory mapping and reads all intervals in file order. Check time reference,
units, dimensionality, finiteness, positive lengths, gaps and ordering.
Copy START, STOP, LON_GEO, LAT_GEO and RAD_GEO to native float64, promoting
the two original big-endian float32 angle fields. Close the input files,
concatenate weekly segments if needed and call the public method once.
The conversion clock covers just this call through `locate`. Include
construction and FITS writing of a time-tagged five-column table in the job.

The [LAT column descriptions](https://fermi.gsfc.nasa.gov/ssc/data/access/lat/lat_data_columns.html)
provide the geographic fields. Interpret east longitude, geodetic latitude
and altitude at START on WGS84. Preserve the mission's time system and
both interval endpoints. This interpretation is an assumption for a
reproducible calculation. No attitude, inertial rotation, interpolation
or replacement orbit solution is inferred. The inertial SC_POSITION
components cannot be compared directly with Earth-fixed components.

## Acceptance before scoring

* The [stager](stage.py) verifies every original size and SHA-256.
  The [separate reader](reference.py) uses the actual FT2 cards, explicit
  byte offsets and big-endian fixed-width records. For the registry it
  independently builds the names, alias mapping, metadata and CSV rows.
  Both use ERFA's `gd2gce` ufunc directly with east longitude in one
  positive turn. This bypasses Astropy's high-level conversions but shares
  their underlying numeric reference. A separate check requires the two
  position radii to agree within two metres at every FT2 sample. The
  largest observed difference in preflight was 0.350 m.
* Reproduce the frozen reference for the selected tier before timing.
  Unmodified Astropy on the locked local build also supplied the complete
  expected file SHA-256 and length. There is no floating-point tolerance
  for agreement with the reference output.
* Start three persistent interpreters per tier, all on the same single
  logical CPU. Use a stock Astropy process, a second stock process and
  the release wheel with just `accelerate_geodetic()`. Neither stock
  process may import Rastropy. Keep numerical pools at one thread.
  Check dependency versions, actual source and binary hashes, scope
  restoration and absence of warnings. Compare the installed files
  with the wheel and source. Only the first visit traces Rust dispatch.
  Require 113 conversions in the registry, 113 prepared scalar conversions
  and 31 vector conversions, or one conversion per spacecraft job.
* Check every visit outside the clocks. Require agreement of input and
  position digests, type, shape, dtype, ownership chain, strides, flags,
  units, ellipsoid, alias identity, label metadata, table schema and
  output records. Hash the complete file, including FITS headers or ECSV
  preamble, then delete it. A failed visit invalidates the tier.
  No sample trimming, replacing outliers or retrying noisy comparisons.

## Timing and analysis

Use the seeded sequence of six-round blocks with every permutation of
the three arms once per block. This balances positions and ordered pairs
of neighboring arms. Run one excluded warm-up per interpreter. Only one
interpreter performs a visit at a time. Collect garbage before each visit.
The full job includes scope entry and exit, path opening, the nested timer,
retaining references for later checks, file writing and close. The job
excludes imports, interpreter startup, data acquisition, instrumentation
of dispatch, file validation and forcing durable storage. Interpret timings
as warm file-cache results. Clocks are in nanoseconds. Peak RSS in KiB is a
process high-water mark including setup and preceding checks.

Report separate medians for stock, repeat and scoped wall time, and the
median of **within-round ratios** of stock over scoped time. Repeat with
process CPU time as a diagnostic. Resample paired rounds 10,000 times
with NumPy's default generator seeded at 3632026 per tier. Use the 2.5th
and 97.5th percentiles of resampled medians. The intervals describe
variation within this run and assume exchangeable rounds. They cannot
capture systematic host or process differences.

If the 95% interval for stock over its unmodified repeat extends outside
[0.95, 1.05], label that clock unstable and withhold the speedup claim.
Otherwise call it faster for a median over 1.05 with lower endpoint above
1, slower for a median below 0.95 with upper endpoint below 1, and
inconclusive in remaining cases. The secondary comparison of individual
and vector stock calls requires **both** controls to pass. Report all
sizes and controls. None adds a project to the
[ten-workflow benchmark](../../workflow-timings.md).

## Reproduce

Use Linux x86-64 with Rust, uv, curl, unzip and taskset from a clean
checkout at the measurement revision. Give each invocation a new directory.
The runner fetches only the original files required for that tier. To
reuse originals, export `EARTHLOCATION_DATA` pointing to a directory
containing files under the exact names in [the manifest](inputs.json).

```sh
study=docs/benchmarks/development363
out=$(mktemp -d)
for tier in sites standard medium large super; do
  bash "$study/measure.sh" "$tier" "$out/$tier"
done
```

Each job writes `records/<tier>.json`. The [hosted matrix](../../../.github/workflows/geodetic.yml)
also publishes compressed records with checksums. A retrieval or build
failure before measurement can be restarted separately with the cause
recorded. A completed timing is never replaced to improve the result.
