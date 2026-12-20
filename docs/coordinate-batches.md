# Constructing and combining sky coordinates

Use the list constructor when other code gives you individual targets or
unequal groups. If you already have two numeric coordinate columns, pass
them directly to SkyCoord. Splitting and rebuilding them can cost more
than the subsequent analysis.

```python
import numpy as np
from rastropy.coordinates import SkyCoord

blocks = [SkyCoord([float(k), k + 0.25], [2., 3.], unit="deg") for k in range(40)]
flat = SkyCoord(blocks)
joined = np.concatenate(blocks)
by_field = np.stack(blocks)
assert flat.shape == joined.shape == (80,)
assert by_field.shape == (40, 2)
```

This import supplies a subclass. When the caller requires the exact Astropy
class, enable acceleration around the existing calls. Previously imported
aliases and previously constructed objects work in this scope.

```python
import numpy as np
from astropy.coordinates import SkyCoord
import rastropy

targets = [SkyCoord(k, 0., unit="deg") for k in range(40)]
with rastropy.capture_dispatch() as events, rastropy.accelerate_coordinates():
    catalog = SkyCoord(targets)
    stacked = np.stack(targets)
assert type(catalog) is type(stacked) is SkyCoord
print(events)
```

The scope temporarily replaces two class methods and the frame helper for
[degree separations](coordinates.md#degree-separations) on the main thread.
Their identities are visible process-wide. Other threads and unrelated
contexts take the original route. Nested scopes share the installation.
Exit restores each binding still owned by the scope. Avoid overlapping
async tasks, foreign patches or concurrent input mutation. To use the
reference implementation inside a scope, use
`with rastropy.use_backend("astropy"):`. The environment setting
`RASTROPY_DISABLE_ACCELERATION=1` also disables acceleration.

## Lists of numbers or angles

If the data already live in NumPy arrays, keep them as arrays. For
Python lists, use the same Astropy classes and pass the same arguments.

```python
import rastropy
from astropy import units as u
from astropy.coordinates import Angle, SkyCoord
from astropy.table import QTable

ra, dec = [17.5] * 1000, [-28.0] * 1000
offsets = [Angle(i / 10, u.arcsec) for i in range(1000)]
with rastropy.accelerate_angle_lists(), rastropy.capture_dispatch() as calls:
    sky = SkyCoord(ra, dec, unit="deg")
    observations = QTable({"offset": offsets})
assert type(sky) is SkyCoord
assert observations["offset"].unit is u.arcsec
print(calls)
```

Astropy normally constructs an angle for every scalar before stacking
them. Rust checks and copies the numbers in order into one array.
Astropy still handles the unit, wrapping, latitude limits, frame,
table metadata and failures. Existing imports work. For scripts use
`python -m rastropy --scope angle-lists --audit script.py`.

* Use CPython 3.12, Astropy 7.2.4 and NumPy 2.5.5 on a supported
  little-endian system with ordinary floating-point settings.
* Pass 32 to 2,000,000 finite numbers of one type per list. Python
  floats and integers and NumPy float32, float64, int32 and int64
  qualify. The integer range is −2⁵³ through 2⁵³. Supply the unit.
* Alternatively, pass scalar `Angle`, `Longitude`, `Latitude` or
  `Quantity` objects of one exact type and native float32 or float64
  dtype with a shared unit. Omit the target unit or use that very unit.
  Extra instance attributes or nondefault source wraps use Astropy.
* General angles support degrees, radians, hour angles, arcminutes,
  arcseconds and milliarcseconds. Latitude accepts degrees and radians
  including the poles. Longitudes must already lie in the default
  half-open range in degrees, radians or hour angles. An explicit
  output wrap is applied by Astropy after assembly.
* Run on the main thread without overlapping patches. The temporary
  `Angle.__new__` is visible process-wide. Other threads and unrelated
  contexts follow Astropy. Use the text parsing scope separately.

For two numeric degree lists with matching output precision, the
[numeric column](#numeric-columns) interface also accepts lists. Use
either `accelerate_coordinates()` on Astropy or `rastropy.coordinates.SkyCoord`.
The local import returns a subclass. See the [test and proof boundaries](benchmarks/development361/PROOF.md).

## Numeric columns

For two existing arrays use the ordinary constructor. The scope preserves
the identity of the original Astropy class and also works with aliases
imported before the scope.

```python
import numpy as np
from astropy.coordinates import SkyCoord
import rastropy

ra = np.array([0., 83.63, 180.], dtype=np.float32)
dec = np.array([-90., 22.01, 90.], dtype=np.float32)
with rastropy.accelerate_coordinates(), rastropy.capture_dispatch() as calls:
    sky = SkyCoord(ra=ra, dec=dec, frame="icrs", unit="deg")
assert type(sky) is SkyCoord
assert calls[("coordinates.SkyCoord.columns", "rust", "canonical degrees")] == 1
assert not np.shares_memory(sky.data.lon, ra)
```

The alternate import `from rastropy.coordinates import SkyCoord` uses a
subclass and needs no scope. Use Astropy 7.2.4 and NumPy 2.5.5 with
default NumPy error handling. The accelerated constructor accepts the
following forms with the ordinary copy policy.

* Supply a pair of Python floats, a pair of identical NumPy float scalar
  types or two plain NumPy arrays. Arrays need matching shapes, rank
  zero through two, 1 to 16,000,000 positions, alignment, C-contiguous
  storage and matching float32 or float64 dtypes. Both byte orders work.
  Dtype metadata and mixed byte orders use Astropy.
* Use positional components or ICRS `ra` and `dec`, or Galactic `l` and
  `b`. Use the default ICRS frame, the corresponding frame class or
  the lowercase name. An unmodified, empty instance of either frame also
  works. Use `unit="deg"`, `unit=u.deg` or a pair of these.
  A pair of plain degree Quantities without metadata may omit the unit.
* Longitudes must be in [0, 360) and latitudes in [−90, 90]. Both
  signs of zero are accepted. Other values go through Astropy, including
  its longitude wrapping, latitude errors and non-finite handling.
* Rust validates the inputs. The returned angle arrays own independent
  storage. A later call reads the inputs again. Masked arrays, distances
  and broadcasting use the reference constructor.

The corrected build delays rotation calculations until a transform is
requested. Fresh-process tests check that opening the first scope leaves
Astropy's angle-unit cache counters unchanged. See the [state checks and
limitations](benchmarks/development224/PROOF.md) and the [SDSS catalog
measurements](benchmarks/development224/REPORT.md).

## Table and FITS columns

Keep the column objects when they carry names, units or metadata.
Astropy reads the FITS file. The accelerated part starts with the
two degree columns. This example uses the original Astropy class.

```python
import numpy as np
from astropy.coordinates import SkyCoord
from astropy.table import Table
import rastropy

rows = np.array([(83.63, 22.01), (83.61, 22.08)], dtype=[("RA", ">f4"), ("DEC", ">f4")])
events = Table(rows, units=["deg", "deg"], copy=False)
with rastropy.accelerate_coordinates(), rastropy.capture_dispatch() as calls:
    sky = SkyCoord.guess_from_table(events)
    explicit = SkyCoord(events["RA"], events["DEC"], unit="deg")
assert type(sky) is type(explicit) is SkyCoord
assert calls[("coordinates.SkyCoord.table", "rust", "degree columns")] == 2
assert sky.data.lon.info.name == "RA" and sky.data.lon.dtype.str == ">f4"
assert not np.shares_memory(sky.data.lon, events["RA"])
```

The numeric limits above apply. Use two exact Astropy `Column` instances
in degrees, or specify the unit when it is missing. One-dimensional
interleaved fields may have positive, aligned strides in whole elements.
Astropy resolves the names in `guess_from_table`, including ambiguous
column errors. The local import also supports direct construction.

Names, formats and descriptions must be strings or absent. The fast
path accepts small ordinary metadata dictionaries with string keys,
primitive values and nested lists, tuples or dictionaries. It excludes
column indexes, masked or custom columns and extra instance state. A
column's lazy `info` state affects which attributes Astropy transfers.
Creating a plain array first can lose that information. The
[parity notes](benchmarks/development225/PROOF.md) cover the exact
assumptions, fallback boundaries and remaining gaps.

Run the [Crab-region example](../examples/crab_events.py) on four local
H.E.S.S. observations. Compare the mask hashes as well as the counts.

```sh
uv run --locked --no-sync python examples/crab_events.py --astropy
uv run --locked --no-sync python examples/crab_events.py
```

See the [timings and independent checks](benchmarks/development225/REPORT.md)
for Gammapy event access, pointing offsets, angular cuts, SDSS and the
simulated catalogs.

## When Rust is used

* Use Astropy 7.2.4 and NumPy 2.5.5, with standard classes, unmodified
  methods and default NumPy error settings. The native extension must
  include `sky_collect`.
* Pass a plain list or tuple of 32 to 1,000,000 homogeneous objects, with
  at most 16,000,000 total positions. Objects must all be original SkyCoords
  or all local SkyCoords. The constructor also accepts homogeneous low-level
  ICRS or Galactic frames. Use only one frame in a batch.
* Each direction needs canonical, finite, contiguous native float64
  longitude and latitude in degrees. Longitude is in [0, 360) with the
  standard wrap angle. Latitude is in [−90, 90]. The data representation is
  unit spherical, with default spherical display, no distance, differential,
  extra attributes or user metadata.
* For the single-argument list constructor use the default copy policy.
  Scalars contribute one row each. Nonempty vectors contribute all rows.
  NumPy concatenation requires vectors. Stacking accepts uniform scalars
  or equal-length vectors. Only a plain integer axis of zero is accelerated.
  Negative zero longitudes take the Astropy route for these NumPy calls.
* The pending-deprecation helper is available locally as
  `rastropy.coordinates.concatenate` and in `rastropy.coordinates.funcs`.
  The scope leaves Astropy's original helper in place.

Other inputs follow Astropy's implementation. If warning provenance,
floating-point status flags or warning-to-error filters are important,
use the reference backend. Astropy's NumPy assembly can process
partially initialized storage and emit different warnings on repeated
calls with identical inputs. The [parity analysis](benchmarks/development223/PROOF.md)
details this limitation and the class identity differences.

## Try an observed catalog

To select and rank high-redshift quasars from a compressed table with
a single vectorized constructor, run the [DR7 example](../examples/sdss_quasars.py)
from the repository root.

```sh
uv run --locked --no-sync python -m examples.sdss_quasars
uv run --locked --no-sync python -m examples.sdss_quasars --astropy
```

This selects 972 objects with redshift above 2 inside the field. For
code that receives separate targets, use the list-based example below.

```sh
uv run --locked --no-sync python examples/sdss_field.py
uv run --locked --no-sync python examples/sdss_field.py --astropy
```

The example reads the bundled SDSS DR7 quasar list, selects 3,985 targets
and displays the five closest to the field center. The
[measurements](benchmarks/development223/REPORT.md) separate target
ranking, coordinate assembly and the cost of reading the file. Large
blocks increase temporary memory and can eliminate the constructor gain.
