`accelerate_angle_parsing()` is an optional context manager for parsing canonical sexagesimal catalogs into original Astropy angle objects. It batches integer parsing in Rust and keeps the original `Angle`, `Longitude`, `Latitude`, and `SkyCoord` classes. Calls outside its admitted domain use the complete original constructor.

```python
import numpy as np
from astropy import units as u
from astropy.coordinates import Angle
from rastropy import accelerate_angle_parsing

text = np.full(10_000, "12:34:56.123456", dtype="U16")
with accelerate_angle_parsing() as scope:
    ra = Angle(text, unit=u.hourangle)

print(scope.snapshot()["counts"])
```

Original imports made before entering the scope can reach the accelerator: it temporarily wraps the original `Angle.__new__` and `SkyCoord.__init__` slots. No replacement coordinate class is introduced. Astropy's broader constructor remains available through whole-original fallback. [Official Angle API](https://docs.astropy.org/en/stable/api/astropy.coordinates.Angle.html), [reference Astropy 7.2.4 constructor](https://github.com/astropy/astropy/blob/v7.2.4/astropy/coordinates/angles/core.py#L148-L203).

| Property | Accelerated domain |
| --- | --- |
| Container | Exact one-dimensional NumPy Unicode `ndarray`, or exact standard Astropy byte-string `Column` |
| Length and width | 256–1,000,000 rows; 1–32 characters per fixed-width field |
| Unicode layout | Native endian, aligned, C contiguous, no dtype metadata; read-only allowed |
| Column layout | Standard trusted scalar getter; strided/read-only byte Columns are copied to Unicode |
| Class | Exact original `Angle`, `Longitude`, or `Latitude` |
| Unit | Exact canonical `u.deg`, `u.hourangle`, or `u.hour`; Latitude admits degrees only |
| Dtype/copy | Default inexact or float64; `copy=True` or `copy=None` |
| Longitude | Nonnegative values and negative zero; negative nonzero values delegate |
| Latitude | −90° through +90°; exact poles require zero minutes and seconds |

The grammar is `[+|-]major:minute:second[.fraction]`, or three components separated by single ASCII spaces. Both separators must match. Fields use ASCII digits; leading zeroes are allowed. Major values are 0–359 for degrees or 0–23 for hours, minutes and whole seconds are 0–59, and fractional seconds have one to six digits. Exterior/repeated blanks, suffixes, exponents, Unicode signs, direction suffixes, a trailing decimal point, or an interior NUL followed by data delegate.

One unsupported or warning-producing row delegates the entire original call before the selected genuine scalar parses run. Plain NumPy byte-string arrays always delegate: their reference route differs from a standard byte Column's decoded-string route. For separate Angle fields, lists, object arrays, subclasses/masked Columns, multidimensional arrays, short or oversized inputs, strided/unaligned Unicode arrays, other units, float32 and `copy=False` also delegate. Inputs are never silently trimmed or split. Allocation-failure equivalence is not promised.

The admitted and tested runtime is a release build on GNU/Linux x86_64 with CPython 3.12, Astropy 7.2.4, NumPy 2.5.5 and PyERFA 2.0.1.5. Relevant sources, bindings, canonical PLY lexer/LR tables, callbacks, NumPy error policy, and numeric controls are checked. The numeric policy requires x87 control word `0x037f` and MXCSR control bits `0x1f80` (nearest rounding, masked traps, DAZ/FTZ off). Genuine native opaque-state capture/key helpers inspect those controls and preserve their own ambient state. The scope does not replay a learned scientific after-state or cache parsed results. Sticky flags and errno are not required clear.

Enter and exit on the main thread in the owning Python context. Scopes are single-use; nested/concurrent installation is rejected. Exceptions restore the original constructor slot. Unsupported runtimes, non-`auto` backends, disable settings and profiling/monitoring enter passively or delegate. `snapshot()` reports accepted arrays/rows, native attempts, genuine normalizer replay calls, container counts, fallback reasons and restoration state.

A complete genuine ctapipe 0.26.0 Yale workflow has passed its declared exact public-output comparison for all 9,096 rows, including original-original stability before candidate comparison. The relation explicitly requires unmasked coordinate/frame outputs and unmasked Quantity components; ordinary table-column masks are retained. Live class/alias/execution facts remain producer observations, and complete hidden-state equivalence is unproved. The [source-bound report](benchmarks/development199/REPORT.md) retains the tests and failures. Both completed timing studies failed their predeclared original-original stability screen, so neither qualifies a speed claim. The generated 100,000-row constructor had a descriptive ratio of 166.26×; this is not a whole-project result. The overall 100×/90% target remains unmet.

Existing public code can use the scope without rewriting the workflow:

```python
from astropy.time import Time
from ctapipe.utils.astro import get_bright_stars
from rastropy import accelerate_angle_parsing

when = Time("J2024")
with accelerate_angle_parsing():
    stars = get_bright_stars(when)
```

The pinned function reads its bundled catalog, parses both coordinate Columns, constructs `SkyCoord`, applies proper motion, converts the differential, removes raw coordinate Columns and selects/deep-copies the returned table. [ctapipe 0.26.0 source, commit f9cf38db170bccdd8606db4a02630b4af5611f2f](https://github.com/cta-observatory/ctapipe/blob/f9cf38db170bccdd8606db4a02630b4af5611f2f/src/ctapipe/utils/astro.py#L70-L249).

The finite warm-parser state diagnostic additionally matched 1,056 saved numeric results and retained floating-environment images across its selected seeds. General hidden-state, allocation, GC, signal, concurrent-mutation and reflection equivalence remain unproved. This working-tree experiment has no new installed-wheel or full-suite acceptance.

## Combined sky positions

The local constructor accepts a sequence with both coordinates in each
element. This route installs no global hooks. Original Astropy imports can
use the explicit scope around the same constructor call.

```python
from astropy import units as u
from astropy.coordinates import SkyCoord as Original
from rastropy import accelerate_angle_parsing
from rastropy.coordinates import SkyCoord

names = ["J000006.53+003055.2", "23:59:59.99 -00:00:00"] * 256
catalog = SkyCoord(names, unit=(u.hourangle, u.deg))
with accelerate_angle_parsing():
    same_positions = Original(names, unit="hourangle,deg")

assert (catalog.ra == same_positions.ra).all()
assert (catalog.dec == same_positions.dec).all()
```

The same vetted runtime and numeric policy as the angle parser apply.
Combined text requires ordinary ICRS coordinates, default representation,
`copy=True` and a single positional input of 256 through 1,000,000 rows.
Use an exact list or tuple of Python strings or a one-dimensional, aligned,
C-contiguous native NumPy Unicode array without dtype metadata. The width
limit is 32 characters **for the whole pair**. Use canonical degrees for
both axes, or hour angles for right ascension and degrees for declination.
The strings `deg` and `hourangle` are also accepted with the ordinary
registry. This path runs on the main thread. Declined calls pass the
original arguments through to Astropy.

For lists and tuples, Rust reads one string at a time while holding the
GIL. A short row uses only its own characters, even after a longer row.
The [sequence checks](benchmarks/development324/PROOF.md) cover padding,
unsupported rows, parser state and the limits of the equivalence argument.
NumPy Unicode arrays still use the separate buffer path.

* Decimal pairs such as `13.98378400 -27.63908200` use degrees on both
  axes. Separate the two fields by one ASCII space. Each field needs 1–3
  digits before the point and 1–12 after it. A leading plus is optional.
  Declination can have a minus, including on zero. Require 0 ≤ RA < 360
  and −90 ≤ Dec ≤ 90. Use `SkyCoord(lines, unit="deg")` inside the scope.
  See [timings and sample code](benchmarks/development324/README.md) and
  [the decimal conversion argument](benchmarks/development323/PROOF.md).
* Compact names start with `J`, include six or seven longitude digits,
  then a mandatory declination sign and six latitude digits. Either field
  can include a decimal point and one or two additional digits.
  Specify units explicitly. The number of digits does not select a unit.
* Colon-separated fields have one ASCII space between them. Six space-separated
  components also work. Up to six fractional digits per seconds field are
  allowed. Negative longitudes, wrapping or warning cases, invalid latitude
  and unsupported formats are delegated as a complete call.
* Catalog names can encode less precision than the original measured
  position. The [SDSS experiment](benchmarks/development220/REPORT.md)
  uses the numeric columns as an independent matching catalog.

During an explicit scope the original `SkyCoord.__init__` and
`Angle.__new__` slots have temporary wrappers. The class objects remain
the same. A foreign replacement of the SkyCoord constructor is retained
on exit and reported as drift. The existing Angle restoration policy
remains unchanged. The `coordinate_batches` and `coordinate_rows` counters
record the combined text route separately. Disable acceleration with
`rastropy.use_backend("astropy")`. See [the evidence and remaining
obligations](benchmarks/development220/PROOF.md).
