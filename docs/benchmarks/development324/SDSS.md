# SDSS DR7 names and Galactic latitude

Repeat the [existing 45-degree selection](../development220/REPORT.md)
with a built-in list of strings as would result from line-by-line input.
The earlier study started with a Unicode array. These timings stand alone.
Both use the [same survey file](https://das.sdss.org/va/qsocat/dr7qso.dat.gz)
and the [same fixed-layout comparison](../../../benchmarks/coordinate_text.py).
Designations encode truncated positions. Do not substitute them for the
published astrometry in scientific work requiring full precision.

Skip the 80 header records and prefix each 18-character identifier
with J. Prepare all 105,783 names before timing. Each job starts with
this list, creates the positions in hour angles and degrees, transforms
to Galactic coordinates and returns the Boolean mask for |b| ≥ 45°.
The accelerated job includes context entry and exit. The fixed-layout
control uses NumPy to extract validated digit positions from these
identifiers before calling numeric SkyCoord. This assumes the fixed
19-character format, with no general input validation.

Use four fresh pinned workers per round. Two run unmodified Astropy,
one uses Rastropy, and one uses the fixed-layout NumPy control. Each
primes its own interpreter with 256 unrelated names. Exclude the
initial traced round and measure 12 rounds in three balanced blocks
from the [four-arm schedule](../development275/schedule.py). Compare
all four angle buffers, classes, dtypes, units and the full mask. Require
73,277 selections, no warnings, unchanged names and restored bindings.

Use the [ZTF timing and repeatability rules](METHOD.md) with seed
3242026 for the bootstrap. The [workflow](../../../.github/workflows/sdss-names.yml)
builds the locked environment with uv and runs the measurement.
The earlier SDSS timings and the ten-project score remain separate.


The [first hosted attempt](https://github.com/BowangLan/rastropy/actions/runs/50258582208)
failed before timing. The input existed only in the local data cache.
The workflow now downloads it into that location and checks the archive
hash before building. No results from the first attempt enter the sample.
