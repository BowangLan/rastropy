# Accelerating FITS work in existing Astropy code

Use one context around a batch. Include opening, accessing data and
closing the files, since HDUs may defer parsing and pixel conversion.
The general `accelerate_fits()` scope keeps the reader classes and public
entry points. The specialized `accelerate_fits_open()` scope also leaves
`fits.open` in place. The separate `getdata`, `getval`, `getheader` and `info` scopes below replace
module functions for the duration of the block. Importing Rastropy alone
leaves the reader unchanged.

```python
from io import BytesIO
from astropy.io import fits
from astropy.nddata import CCDData
from astropy import units as u
import rastropy


def checked_copy(path):
    with rastropy.accelerate_fits():
        ccd = CCDData.read(path, unit=u.adu)
        stream = BytesIO()
        ccd.write(stream, format="fits", checksum=True)
        stream.seek(0)
        with fits.open(stream, checksum=True, memmap=False) as hdus:
            if hdus[0].verify_checksum() != 1:
                raise ValueError("Invalid FITS checksum")
            return hdus[0].data
```

Use the unit appropriate to the detector. Here the inputs contain counts
in ADU. Pass a new buffer or an explicit destination for each write.

## Supported builds for header and keyword reads

The `fits.open`, `fits.getdata`, `fits.getval`, `fits.getheader` and `fits.info`
scopes described here use Astropy 7.2.4
on little-endian Linux with standard CPython 3.11 and NumPy 2.4.6, or
CPython 3.12 or 3.13 and NumPy 2.5.5. On other combinations they leave
the functions untouched. The [three-version comparison](benchmarks/development371/README.md)
describes the checks and exclusions. The published times use 3.12.

## Opening an image once

Use `fits.open` when you need several extensions, slices or repeated
access to the same image. This example keeps the science and error
arrays from one JWST exposure.

```python
from astropy.io.fits import open as open_fits
import numpy as np
import rastropy as rt


def science_and_error(path):
    with open_fits(path) as hdus:
        return hdus[1].data, hdus[2].data


original = science_and_error(path)
with rt.accelerate_fits_open():
    fast = science_and_error(path)

for a, b in zip(original, fast, strict=True):
    np.testing.assert_array_equal(a, b, strict=True)
```

Both calls return ordinary Astropy arrays that remain usable after
the file closes. Keep the underlying files intact while using mapped
data. Within one open file, repeated access to the same HDU gives the
same cached array and header. Separate `fits.getdata` calls give fresh
objects. This distinction matters when editing an array in place.

The [new scope](../src/rastropy/_fits_open.py) lets Rust identify ordinary
local image HDUs, then constructs Astropy's own `PrimaryHDU` or `ImageHDU`.
It can also decode a header when first requested. Even aliases imported
before entering the scope work. Astropy still decides when to read more
HDUs and how to map, copy or scale data. A single file can use both
readers. Tables, compressed images and most scaled images take the
original construction path. For a series of scaled unsigned 16-bit
frames, try the general `accelerate_fits()` scope separately.

In the [earlier comparison of 15 JWST files](benchmarks/development374/README.md), the fastest
approach for the science and error planes was one direct `fits.getdata`
per plane, 2.59 ms in `accelerate_fits_getdata()`. When the task also
needed the quality and two variance images, `accelerate_fits_open()`
was fastest among the options tested at 16.17 ms. The
[five-method report](benchmarks/development374/REPORT.md) predates
[direct unsigned reads](#reading-unsigned-images).

[Try the Hubble example](scripts.md#read-both-detectors-in-one-open-file)
or review the [checked limits and outstanding gaps](benchmarks/development374/PROOF.md).

## Reading image arrays

If the science data are in the first extension, pass `ext=1` in **both**
versions of the script. With the default extension and an empty primary
HDU, Astropy checks the whole HDU list before trying the first extension.
The accelerated call preserves this behavior, including any warnings that
require falling back to Astropy. On a primary image, leave out `ext` or
use `ext=0`.

```python
from astropy.io import fits
import numpy as np
import rastropy as rt

original, h1 = fits.getdata(path, ext=1, header=True)
with rt.accelerate_fits_getdata():
    fast, h2 = fits.getdata(path, ext=1, header=True)

# The arrays remain usable after leaving the scope.
np.testing.assert_array_equal(original, fast, strict=True)
assert h1.tostring() == h2.tostring()
```

Rust checks the header blocks, determines the offset and reverses the FITS
axes into NumPy order. The same Astropy reader makes the array in both
cases. With default memory mapping, the operating system can defer reading
most pixels until use. Setting `memmap=False` reads the entire plane into a
private buffer. Requesting `header=True` also returns a fresh Astropy
`Header`. Every call checks the file again.

Use `fits.getdata` through the module. An earlier `from astropy.io.fits
import getdata` keeps its original binding. The shortcut handles ordinary
local uncompressed `.fits` files with one to four unscaled image axes,
optionally selected by a nonnegative integer HDU number. Tables as targets,
named extensions, compressed or scaled images and explicit checksum
verification stay with Astropy by default. For unsigned CCD frames stored
with `BZERO`, see [below](#reading-unsigned-images) or the separate
[private image buffer path](#private-fits-reads).
See [exact limits and checks](benchmarks/development373/PROOF.md) and
[try the same script both ways](scripts.md#read-a-local-fits-image).

[Compare the two scopes on 33 real files](benchmarks/development373/README.md).
On ten TESS frames the image scope ran **6.88×** as fast for the mapped
arrays and **1.16×** for full copies. Writing a cutout cube ran **3.20×**
as fast. The general scope was faster on five unsigned M13 images in this
earlier comparison with `unsigned=False`.

## Reading unsigned images

Many CCD frames store each pixel as a signed 16-bit number with a header
offset of 32,768. JWST quality planes often use the 32-bit version.
Both calls below return the physical unsigned values.

```python
import numpy as np
from astropy.io import fits
import rastropy as rt

original = fits.getdata(path)
with rt.accelerate_fits_getdata(unsigned=True):
    pixels = fits.getdata(path)
np.testing.assert_array_equal(original, pixels, strict=True)
```

Rust checks the scale and offset, then changes the sign bit and byte order
in one pass. For default reads it copies from the raw pixels into a new
array. With `memmap=False` it can reuse a private read buffer. Either way
you get a writable, native-endian array that owns its pixels. No changes
reach the file. A request for `memmap=True` on a scaled plane still raises
Astropy’s error. For a JWST quality plane use `fits.getdata(path, ext=3)`
after checking the HDU list.

The option adds ordinary 16-, 32- and 64-bit images up to 1 GiB with
`BSCALE=1` and `BZERO=2**(BITPIX-1)`. General scaling, blank sentinels
and ambiguous headers go through Astropy. The same scope handles unscaled
images as above. [Check the conditions and evidence](benchmarks/development376/PROOF.md)
or [sum five M13 exposures](scripts.md#sum-unsigned-ccd-images).

On the [15 JWST files](benchmarks/development376/README.md), calling
`fits.getdata` on each of five planes took 98.65 ms with Astropy,
31.30 ms with the default scope and 8.81 ms with `unsigned=True`.
Only the third plane uses the unsigned convention. This experiment
kept separate calls in every method. It did not time `fits.open`.

## Printing FITS summaries

To see which extensions a file contains, call [`fits.info`](https://docs.astropy.org/en/stable/io/fits/api/files.html#astropy.io.fits.info).
Use `output=False` to get one list of tuples per file. Each row gives
the index, name, version, HDU type, card count, dimensions, format and
an extra field. Images keep their FITS axis order.

```python
from astropy.io import fits
import rastropy as rt

original = fits.info(path, output=False)
with rt.accelerate_fits_info():
    fits.info(path)                          # print the summary
    fast = fits.info(path, output=False)      # inspect it in Python
assert fast == original
```

Rust walks the padded HDUs and extracts these fields. Astropy's own
`HDUList.info` assembles the tuples or formats and flushes the text.
You can pass a text file opened for writing or an `io.StringIO` to
`output=`. A write failure propagates without printing the report again.

Use ordinary, stable local `.fits` paths with a primary HDU and up to
127 further uncompressed images or binary tables. Headers can occupy
up to 16 blocks of 2,880 bytes each. The scan can read ahead into a data
block and skips large payloads without constructing arrays. It keeps no
file cache. If a later HDU is unsupported, Astropy handles the entire
call. Extra keywords such as `checksum=True`, compressed files and
open input streams use Astropy as well.

Use `fits.info` through the module in this scope. Previously imported
aliases and calls on already open `HDUList` objects keep their original
implementations. Try the [Hubble example](scripts.md#list-the-extensions-in-a-directory)
and see the [tested domain and proof limits](benchmarks/development372/PROOF.md).

[Compare printing, returning rows and writing a report](benchmarks/development372/README.md).
The 56-file report took **75.03 ms** with Astropy, **62.50 ms** with
`accelerate_fits()` and **2.76 ms** with `accelerate_fits_info()`.

## Reading one keyword from each exposure

Use the separate `accelerate_fits_getval()` context for repeated
[keyword reads](https://docs.astropy.org/en/stable/io/fits/api/files.html#astropy.io.fits.getval).
It wraps the module function for the block, so call it through `fits`.
Previously imported aliases continue to use the original.

```python
from astropy.io import fits
import rastropy as rt

# Local JWST rate files with an empty primary array
original = [fits.getval(p, "GRATING") for p in paths]
with rt.accelerate_fits_getval():
    fast = [fits.getval(p, "GRATING") for p in paths]
assert fast == original
```

Astropy normally opens each file, builds a Header and looks up the value.
Here Rust checks the header bytes, locates the first matching card and
returns simple text. Numbers and logical values use Astropy’s Card parser.
The default rereads the file on every call, so a later call can see an edit.

For a read-only archive, `rt.accelerate_fits_getval(assume_immutable=True)`
keeps up to 64 validated primary headers until exit. Use this option only
when names, contents and read access stay fixed for the entire block.
For code you control, another option is one
`fits.getheader(p, do_not_scale_image_data=True)` per file followed by
several lookups on that header.

[Compare both Astropy strategies with the two Rust modes](benchmarks/development369/README.md)
on 15 public JWST exposures. With one detector lookup per file the
default reader was faster than the fixed mode. With 1,305 lookups the
fixed mode had the lowest elapsed time.

The shortcut requires a [supported build](#supported-builds-for-header-and-keyword-reads), an ordinary
local `.fits` file and a supported primary header of up to 16 FITS blocks.
Named extensions, pixels in the primary HDU, long strings, wildcards,
compressed files and other unqualified inputs stay with Astropy.
See [assumptions and differential tests](benchmarks/development369/PROOF.md)
and [the fixed-slit exposure example](../examples/jwst_exposure_groups.py).

## Reading editable headers

For local primary headers and first extensions, use the separate
`accelerate_fits_getheader()` scope. With a Hubble COS event file, for
example, the first extension describes the event table.

```python
from astropy.io import fits
import rastropy as rt

original = fits.getheader(path, ext=1)
with rt.accelerate_fits_getheader():
    fast = fits.getheader(path, ext=1)

assert fast.tostring() == original.tostring()
fast["REVIEWED"] = True  # Edit this Header in memory
```

Rust checks the declared size, axes, header termination and padding. It
passes only the requested cards to the Python builder. Each call opens
the file again and returns fresh, ordinary Astropy objects. It reads
at most 46,080 bytes for the primary header or 92,160 bytes when looking
for the first extension. The file must stay unchanged during that call.
When several lookups need the same header, keep it and index it directly.

Use module lookups on a [supported build](#supported-builds-for-header-and-keyword-reads).
The direct path supports an
unscaled primary with zero to four axes or an ordinary image or binary
table at position 1 after an empty primary. Each header must end in
at most 16 blocks. Named or later extensions, checksums, scaled storage,
compressed files, unusual layouts and user-provided streams use Astropy.
A separately imported alias keeps its binding. The scope also applies
to calls that go through `astropy.io.fits.convenience.getheader`.

[Compare `getheader`, `fits.open` and the two Rust paths](benchmarks/development370/README.md)
or [reproduce the Hubble exposure list](scripts.md#read-an-exposure-list-from-fits-headers).
When `accelerate_fits()` changes the card parser on Python 3.12, it
disables the direct reader. Use the separate scope on its own.

See the [Hubble and catalog examples](../examples/fits_exposure_inventory.py)
and [assumptions, tests and proof limits](benchmarks/development370/PROOF.md).

## What changes

The main-thread context temporarily installs wrappers on Astropy's
Header class and private HDU methods. It also includes the table contexts
[`accelerate_fits_text()`](fits-text.md) and
[`accelerate_fits_bits()`](fits-bits.md) as well as
[`accelerate_fits_columns()`](fits-columns.md). Astropy continues to
control file opening, lazy loads, data caching, WCS, units, header
updates, extension order, padding, warnings, checksum encoding and close.

| Operation | Eligible work in Rust |
|---|---|
| Header parsing | Scan consecutive printable ASCII card images and identify ordinary keywords. Astropy parses ambiguous keys, comments and values. |
| Binary table fields | Decode fixed numeric column definitions and stage string values. Astropy checks formats and owns arrays and listeners. |
| Read pixels | Apply the FITS zero offset and swap byte order in one pass for unsigned 16, 32 and 64-bit data or signed bytes. |
| Write pixels | Create a big-endian storage buffer from the corresponding physical integers. |
| Loaded image DATASUM | Sum storage words directly from integer or 32/64-bit float images, including read-only arrays. |
| Raw checksum | Sum contiguous byte streams with an optional 32-bit seed. |

The image paths target exact PrimaryHDU and ImageHDU instances and
ordinary aligned C-contiguous ndarrays of one to six dimensions,
4 KiB to 1 GiB inclusive. Reading requires unit scale, the conventional
offset, no BLANK and enabled unsigned handling. Strict memmap requests
go through Astropy. Header scanning requires 16 to 262,144 complete
80-byte records with no separator. The raw checksum path accepts zero
to 1 GiB of bytes. Eligibility is per operation. A compressed or
unusual image can still contain an ordinary header. Other conversions,
including general scaling and strided sections, use Astropy.

Keep the standard Astropy methods and default numeric semantics in place.
The measured environment is little-endian CPython 3.12 with Astropy 7.2.4
and NumPy 2.5.5. Concurrent mutation of arrays, mappings, files or class
definitions during an operation is outside the contract. Other threads
may see wrappers but use the original methods. Rust retains the GIL.
Use `rastropy.use_backend("astropy")` or set
`RASTROPY_DISABLE_ACCELERATION=1` for a reference run. Wrap the context in
`with rastropy.capture_dispatch() as calls:` to inspect the successful
operations afterwards. Capturing routes adds overhead.

For a single small header, setting up the context can cost more than it
saves. The [Hale study](benchmarks/development236/REPORT.md) measures
the complete batch including entry and exit. See its
[parity contract](benchmarks/development236/PROOF.md) and
[reproduction steps](benchmarks/development236/REPRODUCE.md).

## Private FITS reads

`accelerate_fits()` can now decode a newly read file allocation in
place when using `memmap=False` on a regular file in read-only mode.
Astropy still reads the storage bytes and restores the file position.
The eligible destination is the sole owner of a contiguous, full-width
buffer. Rust reverses each storage word and toggles its high bit for
the pseudo-integer convention. The result belongs to the caller.
This works with previously imported `fits.getdata` as well as lazy
HDU access. There is no cache of returned arrays. Mapped data, in-memory
buffers, updates and compressed streams retain the existing paths.
The [Palomar batch study](benchmarks/development251/REPORT.md) includes
the cost of entering and leaving the context.

## Preparing a CCD image

For unsigned 16-bit CCDs with a row overscan, the additional
`prepare_ccd_image` helper can calculate the flat response and select
a region while avoiding full floating-point intermediate images.
This is an explicit API for a particular recipe. The scope above cannot
replace arbitrary NumPy operations in user code.

```python
import numpy as np
from rastropy.nddata import prepare_ccd_image
from rastropy.convolution import Gaussian2DKernel, interpolate_replace_nans

masked = prepare_ccd_image(
    "object.fits",
    "flat.fits",
    data_columns=slice(2048),
    overscan=slice(2056, 2072),
    window=(slice(4096), slice(None)),
    limits=(0.8, 1.2),
)
bad = np.isnan(masked)
repaired = interpolate_replace_nans(masked, Gaussian2DKernel(2))
```

The slices and cuts above are examples for the specific LFC exposures.
Choose them for the detector and science goal. If a separate mask is
unnecessary, passing `kernel=Gaussian2DKernel(2)` to the helper lets it
repair its own new buffer before returning it. Keep original flags for
scientific analysis. Filling a missing pixel cannot reconstruct its
true flux.

* Both inputs must be equally shaped, two-dimensional uint16 arrays
  or pseudo-unsigned 16-bit FITS images without BLANK, with unit scale
  and BZERO 32768. Use stable local paths. Arrays and files may be
  mixed. Astropy opens paths with memory mapping and automatic scaling
  disabled for the stored pixels. The helper does not return headers.
* Use disjoint unit-step slices for data columns and overscan columns
  of the original detector. Each row in each exposure gets its own
  float32 overscan mean. The median uses the entire corrected flat
  across all rows in the data columns. The window refers to this
  trimmed geometry. The ratio of corrected flat to median must fall
  within the inclusive float32 limits or the science pixel is marked
  NaN. Science values have the overscan subtracted. There is no flat
  division of science data, uncertainty propagation or WCS adjustment.
* The optional kernel acts within the selected window, with the same
  [boundary behavior](convolution.md#interpolating-missing-pixels)
  as `interpolate_replace_nans`. The output is a new writable C-order
  float32 array. A zero median runs the NumPy expression with the
  caller's floating-point error policy.
* On the locked runtime Rust accepts contiguous aligned native arrays
  or pairs of eligible stored frames of at most 2²⁷ samples each.
  Overscan widths must be powers of two from 1 through 64. Other
  supported layouts and widths use NumPy. See the [parity argument
  and exclusions](benchmarks/development251/PROOF.md).
