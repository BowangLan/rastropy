# Combining photometry with redshifts

## Question

How fast is the original `astropy.table.hstack` when joining the columns
of two already matched catalogs? How much of the saving remains after
FITS input, ID checks, filtering and output? Is it worth keeping just
the required columns before stacking? Each input size gets four clocks
and the same two source files.

[Astropy's horizontal stack](https://docs.astropy.org/en/stable/api/astropy.table.hstack.html)
aligns rows by position. It does not find matches. In the
[Legacy Surveys DR9 file description](https://www.legacysurvey.org/dr9/files/),
the 9.1 photometric redshift sweep is aligned to the corresponding
9.0 photometry sweep. The [example](../../../examples/legacy_photoz.py)
checks `RELEASE`, `BRICKID` and `OBJID` at every position before use.
See [Photutils](https://github.com/astropy/photutils/blob/3.1.1/photutils/psf/_components.py#L1288-L1294)
for a separate use of horizontal stacking with fitted values and errors.
Its [PSF tests](PROOF.md) supply compatibility evidence only.

## Input records

Use the northern [photometry](https://portal.nersc.gov/cfs/cosmo/data/legacysurvey/dr9/north/sweep/9.0/sweep-180p045-190p050.fits)
and [redshift](https://portal.nersc.gov/cfs/cosmo/data/legacysurvey/dr9/north/sweep/9.1-photo-z/sweep-180p045-190p050-pz.fits)
files for the same sky area. [Stage the data](stage.py) after checking
both original hashes against the
[sweep](https://portal.nersc.gov/cfs/cosmo/data/legacysurvey/dr9/north/sweep/9.0/legacysurvey_dr9_north_sweep_9.0.sha256sum)
and [photo-z](https://portal.nersc.gov/cfs/cosmo/data/legacysurvey/dr9/north/sweep/9.1-photo-z/legacysurvey_dr9_north_sweep_9.1-photo-z.sha256sum)
manifests pinned in the script. The original files are unchanged.
For smaller jobs write a new FITS file with the first records, adjusting
only `NAXIS2` and the zero padding to complete the final 2,880-byte block.
The originals have no checksum cards. This avoids reading the remaining
survey rows in the small jobs.

| Tier | Objects | Both input files | Selected | Complete rounds |
|---|---:|---:|---:|---:|
| Medium | 16,384 | 8,308,800 B | 2,210 | 30 |
| Large | 131,072 | 66,113,280 B | 17,231 | 24 |
| Full sweep pair | 2,014,996 | 1,015,608,960 B | 264,833 | 18 |

The smaller sets are nested prefixes. This is one sky area. The selection
is an illustrative workload, with positive r-band flux, positive median
photo-z and photo-z standard deviation below 0.1. It is not a prescription
for selecting galaxies or interpreting redshift quality.

## Work and boundaries

* Load each FITS table with `Table.read` and memory mapping. Keep the
  original byte strings, endian order, units and metadata. Use the FITS
  parser's silent option on input for survey-specific unit names. The
  write still emits five warnings for `nanomaggy`. Check each message
  and the stored units. Require identical object identifiers.
* **All columns** combines all 115 and 14 fields with
  `hstack(tables, join_type="exact", table_names=["photo", "z"])`.
  The result contains 504 bytes per object. It includes a five-element
  vector, text and logical flags, as well as scalar numbers.
* **Projected columns** first constructs two tables referencing only the
  required 11 and 8 fields, including the three IDs on each side.
  The same `hstack` produces 80 bytes per object. Both options still
  open and check both files. The final selection keeps 16 columns and
  one copy of each ID, 70 bytes per object.
* The **method clock** surrounds a call to the example's `combine`,
  which calls `hstack` once. The **job clock** includes scope entry
  and exit, reads, ID checks, optional projection, that same stack,
  selection and closing the new output FITS file. It also includes
  the nested timer, a function call and saving references for inspection.
  Holding the input and joined tables for checks defers their destruction.
  These two clocks overlap. Never sum them. This is a warm filesystem
  comparison. Exclude setup, network, interpreter launch, imports,
  pre-call garbage collection, later inspection and file removal.
* Record process CPU time as well as elapsed nanoseconds and report
  process high-water RSS. The high-water mark includes setup, checks
  and previous iterations in that interpreter. It is not the memory
  attributable solely to `hstack`.

## Validation and timing rules

The [independent reader](reference.py) parses this fixed subset of FITS
cards and obtains the field offsets directly. It hashes every column
from the row bytes, decodes ASCII logical values, checks the ID columns,
applies the cuts with scalar big-endian floats and hashes the selected
row indices and 70-byte packed records in order. Check against the
[three pinned results](reference.jsonl). The reader rejects unsupported
formats, scaling and shapes. It is specific to these files.

The [runner](run.py) checks the original and staged inputs, Astropy source
files, Rust binary, worker identity, one CPU and one-thread limits.
Use CPython 3.12.16, Astropy 7.2.4 and NumPy 2.5.5. Use six persistent
interpreters per tier. For each column choice, stock and a repeat use
the same script with no Rastropy imports. The third process enables
`accelerate_hstack()` from the installed release wheel. Keep one
interpreter active at a time. In one untimed warm-up per interpreter,
require exactly one Rust stack in each scoped job. Turn off dispatch
recording during timing. Require every recorded column hash, shape,
order, unit, parent link, ownership, selected index digest, warning
and complete FITS file to match the stock gate for the column choice.
The final file must also agree across column choices. Abort on mismatch.

Use the [fixed order](study.py) with seed 3622026 and blocks of six
rounds. Each path appears once per position and precedes each other
path exactly once within a block, counting neighbors within rounds.
Keep all measured rounds and outliers. No adaptive stopping. The
local preflight is separate from the published timing run.

Compute a speedup as the median within-round ratio of stock to scoped
wall time for identical inputs. Show marginal time medians separately.
Use 10,000 paired percentile bootstrap resamples with NumPy seed 3622026
per tier and report 95% intervals. Withhold a speed claim if the interval
for stock over its unmodified repeat extends outside 0.95–1.05. Otherwise
label a gain for a median over 1.05× with lower bound over 1, a slowdown
for a median below 0.95× with upper bound below 1 and the rest inconclusive.
Use the same rules for a secondary comparison between the two stock
jobs, requiring both job controls to pass. That comparison measures
the effect of changing the columns requested and earns no Rust credit.
Intervals describe one worker per size. No project is added to the
[workflow comparison](../../workflow-timings.md).

## Reproduce the clocks

From a clean checkout at the measured revision, use Linux with Rust,
uv, curl, taskset and unzip. To reuse verified originals, set `LEGACY_DR9`
to their directory. Without it each invocation downloads both files.
Each output directory must be new.

```sh
out=$(mktemp -d)
for tier in medium large super; do
  bash docs/benchmarks/development362/measure.sh "$tier" "$out/$tier" || exit 1
done
```

## Data credits

We thank the DECaLS, BASS and MzLS teams of the DESI Legacy Imaging
Surveys, the observatories, funders and the NERSC data service.
See [Dey et al. (2019)](https://arxiv.org/abs/1804.08657) and the
[complete survey acknowledgments](https://www.legacysurvey.org/acknowledgment/).
The Photometric Redshifts for the Legacy Surveys catalog
([Zhou et al. 2023](https://arxiv.org/abs/2309.06443)) received funding
through grant DE-SC0007914 from the Office of High Energy Physics in the
US Department of Energy's Office of Science.
