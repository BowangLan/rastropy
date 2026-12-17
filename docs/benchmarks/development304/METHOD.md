# Celestial image headers and downstream workflows

This measures a recurring operation from the [source survey](../development229/SURVEY.md).
WCS construction appeared in eight of the ten selected repositories.
The counts describe those inspected files. Their frequency in work by all
astronomers is unknown.

## Preregistered comparisons

Each job uses a locked uv environment on Python 3.12.16, a newly built
release wheel, and fixed thread variables. See [measure.sh](measure.sh)
and the [public workflow](../../../.github/workflows/wcs-header.yml).
Run from a clean checkout with a fresh directory on Linux for each task.

```sh
for task in kepler tiles tess raw export mosaic
do
    bash docs/benchmarks/development304/measure.sh "$task" "$(mktemp -d)"
done
```

The first [public run](https://github.com/BowangLan/rastropy/actions/runs/50102482885)
timed out on both archive downloads before those measurements began.
Its four completed tasks predate the warning guard and are excluded.
The complete rerun uses the [pinned public tiles](https://github.com/BowangLan/rastropy/tree/a4b82afb9b8337309500cc6892267709d8d50b4e)
from the [2MASS All-Sky Atlas Image Service](https://doi.org/10.26131/IRSA121).
These images came from the Two Micron All Sky Survey by the University of
Massachusetts and IPAC at Caltech, supported by NASA and NSF. Caltech
operates the NASA/IPAC Infrared Science Archive under contract to NASA.
The original manifest remains authoritative for every data digest.

The [first comparison using those tiles](https://github.com/BowangLan/rastropy/actions/runs/50104035278)
predates the `TIMEPIXR` bounds and isolated `WCSNAMEP` check. Keep its
results separately for replication. Repeat all six jobs on the guarded
version after a keyword sweep in a separate process. Use the later version
for the main result, regardless of which runs are faster. Apply the same
paired decision rule to both and compare the output digests across runs.

Stock and control use the unchanged Astropy class. Current uses
`rastropy.accelerate_wcs_headers()` with ordinary Astropy imports.
All clocks include scope entry and restoration. The warm-up checks native
dispatch counts and is discarded. Timed visits turn tracing off. Twelve
paired rounds use two shuffled blocks of all three-arm permutations.
The four-arm mosaic uses three balanced blocks using the earlier
[Williams design](../development275/schedule.py). All seeds and orders are
in [study.py](study.py). No time-based stopping or outlier removal.

* `kepler` constructs 17 TAN WCS objects from aperture headers in
  [Kepler-69 light curves](../development215/notebook/data.json), six
  passes per clock. `tiles` constructs eight SIN objects from 2MASS
  [M17 tiles](../development269/inputs.json), eight passes. These short
  tasks repeat to reduce timer noise. Repetition adds no new observations.
* `tess` constructs 20 fourth-order TAN-SIP objects, including inverse
  coefficients, from the science and uncertainty headers in ten
  [TESS full-frame images](https://archive.stsci.edu/missions-and-data/tess/data-products)
  with [pinned hashes](../development302/inputs.sha256). `raw` uses the
  corresponding padded strings. Both time a single pass. The four
  constructor jobs time list construction and retain each result. They
  exclude file reads, original card verification during setup, and output
  checks. Report milliseconds per WCS. No transform or parsed-header cache.
* `export` times the [footprint script](../../../examples/tess_footprints.py)
  from local FITS open through ECSV write and scope exit. This reads header
  metadata and calculates celestial corners without reading pixel arrays.
  One clock covers all 80 rows. File-system caches can be warm.
* `mosaic` runs the frozen [Reproject guide](https://github.com/astropy/reproject/blob/642008f8454b7dc93a494b07650ea571b086d18a/docs/mosaicking.rst)
  with eight cached 2MASS tiles in a fresh process per visit. The
  [original observer](../../../benchmarks/m17.py) retains the 26 source
  units, local responses, request order, ordinary and background-corrected
  mosaics, plots and state. Previous uses the existing
  [mapping and sampling scope](../development291/METHOD.md) alone.
  Current adds header preparation inside the timer. The incremental
  comparison is previous / current. Stock / current measures both
  optimizations together. Only this case replays a selected project.
  Startup, package imports before timing, network and output auditing
  are excluded. Stock workers never import Rastropy.

Jobs use one logical CPU each except the guide, which uses the same
two to four available CPUs across arms to permit the existing parallel
mapper. Wall and process CPU clocks are in nanoseconds. Peak RSS in KiB
includes preparation and observations and is shared across arms except
for the isolated guide workers.

## Evidence and decision rule

Require every visit's observed record to match the initial stock result.
Check header bytes before and after, shape, Python attributes, WCS export,
all SIP arrays and origin, probe sky positions, inverse positions and
footprints. Record ordered warning categories and messages. For the export
compare all columns and the ECSV digest. Require the guide to match the
[historical evidence](../development290/super.json) in full. Check the
same binary within a job, original bindings after scopes, and inputs and
sources at both ends. Stop on discrepant evidence.

Report median paired wall ratios with percentile 95% intervals from
10,000 bootstrap resamples of entire rounds, seeded 3042026. Require
the control interval inside [0.95, 1.05]. Otherwise report the estimates
as unstable. With a stable control, require a lower bound of 100 for a
100× result. A gain requires median above 1.05 and lower bound above 1.
A regression requires median below 1/1.05 and upper bound below 1.
All other effects are inconclusive. These intervals describe variation
on a single runner per task and give no population guarantee.
