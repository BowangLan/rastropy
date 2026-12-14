# FITS catalog columns

Use this for a large table of text identifiers or numeric fields stored as
FITS ASCII text. Reading a header or a binary column of floats stays in
Astropy. The first access to a text column usually does the conversion.
Once the field is cached, repeated lookups return the same object.

## Keep existing imports

```python
import rastropy
from astropy.io import fits

with rastropy.capture_dispatch() as calls, rastropy.accelerate_fits_text():
    with fits.open("Superset_DR12Q.fits", memmap=True) as hdus:
        names = hdus[1].data["SDSS_NAME"]
        assert names is hdus[1].data.field("SDSS_NAME")
        print(names[0], names[-1])

print(calls)
```

The [SDSS catalog](https://www.sdss4.org/dr15/algorithms/boss-dr12-quasar-catalog/)
example also works with `from rastropy.io import fits`. The original
`fits.open` and `fits.getdata` functions and the FITS record classes
keep their identities. Keep the operations you want to accelerate inside
the scope. This includes access after `getdata`, edits, `writeto` or an
update-mode close that flushes the file. Exiting the scope leaves existing
field values and cached objects usable.

## Read a Table or QTable

```python
from rastropy.table import Table

catalog = Table.read("Superset_DR12Q.fits", hdu=1, character_as_bytes=False)
print(catalog["SDSS_NAME"][:3])
```

The original SDSS file contains unit strings such as `-` and
`nanomaggies` that trigger Astropy warnings. The [full-table check](benchmarks/development232/sdss_table.py)
compares the category and text of each warning as well as all 23 columns.

The Rastropy classes enter the scope automatically for `format="fits"`
and format detection. The standard table reader defaults to byte strings.
Keep that default if bytes are what the application needs. Requesting
Unicode changes the data type and memory use. An original Astropy
`Table.read` call needs the explicit scope for acceleration.

The [FITS file options](https://docs.astropy.org/en/stable/io/fits/api/files.html)
and [table guide](https://docs.astropy.org/en/stable/io/fits/usage/table.html)
explain Astropy's interfaces. The implementation targets Astropy 7.2.4
and NumPy 2.5.5 on little-endian machines. A different version disables
these native routes. Use `with rastropy.use_backend("astropy"):` to
compare against the reference. `RASTROPY_DISABLE_ACCELERATION=1`
also disables them.

## What can use Rust

| Dispatch name | Eligible field | Work that stays in Astropy |
| --- | --- | --- |
| `fits.decode_ascii` | Fixed-width ASCII bytes expanded to Unicode, including embedded NULs | Deciding to decode, scalar access, cache insertion and views |
| `fits.encode_ascii` | Cached contiguous native Unicode values written to a disjoint, writable, equally wide byte field | Blank normalization, headers, file layout and flushing |
| `fits.ascii_numbers` | FITS `TABLE` fields with signed integer or float64 output, including Fortran D exponents | Column definition, scaling, invalid-field errors and cache state |

The adapters require ordinary one-dimensional FITS character arrays of
at least 4,096 rows, with disjoint records and a positive stride. Each
field can have up to 2²⁶ stored characters across all rows. Text widths
range from 1 to 4,096, numeric widths from 1 to 128. Numeric columns
also have a 2²⁴ row limit. Numeric conversion supports ordinary finite
decimal values, blanks and eligible null markers when Astropy's fill
value is zero. Unsupported data, including malformed numbers and
non-ASCII characters, go back to Astropy for conversion or errors.

The context temporarily wraps three private FITS helpers. Use it from
the main thread with ordinary unmodified Astropy code. Avoid concurrent
changes to the data or libraries. Rust holds the GIL in these helpers.
A shadow output protects the public destination until validation succeeds.
An unsuccessful encode goes through Astropy's own partial-write and
error handling. Width expansion can require four bytes per character
plus temporary storage.

See the [benchmarks and caveats](benchmarks/development232/REPORT.md),
[parity evidence](benchmarks/development232/PROOF.md) and
[tests](../tests/test_fits_text.py).
