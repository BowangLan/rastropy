# Packed flags in FITS tables

FITS uses `X` for packed bits. Astropy exposes those bits as rows of
Booleans. An event table might store two 32-bit fields in eight bytes
per record. Accessing both fields then materializes 64 bytes per event.
Rust accelerates this conversion and the reverse operation during
column construction and writeback. The returned arrays keep Astropy's
shape and memory requirements.

## Existing scripts

Use `uv run python -m rastropy --scope fits-bits --audit analysis.py`.
For other FITS work too, `--scope fits` combines bit conversion with
[images and headers](fits-images.md) and [text columns](fits-text.md).
There is no need to change imports. The API also works inside a program.

```python
from astropy.io import fits
import rastropy

with rastropy.capture_dispatch() as calls, rastropy.accelerate_fits_bits():
    with fits.open("fermi-w448.fits", memmap=True) as hdus:
        events = hdus["EVENTS"].data
        source = events["EVENT_CLASS"][:, 24]
        front = events["EVENT_TYPE"][:, 31]
        selected = events["ENERGY"][source & front]
print(len(selected), calls)
```

Astropy stores the most significant bit first. The [Fermi Pass 8
definitions](https://fermi.gsfc.nasa.gov/ssc/data/analysis/documentation/Pass8_usage.html)
assign SOURCE to bit 7 and FRONT to bit 0. In a 32-bit field, those
positions are `31 - 7` and `31 - 0`. This example illustrates flag
selection. Scientific analysis needs additional cuts and the appropriate
instrument response and exposure model.

Run the [complete selection and export](../examples/fermi_flags.py)
from a synced checkout with an empty output directory. The download
is about 354 MiB. The second run should print 1,902,893 events and
the audit should show Rust packing and unpacking. Keep the original
mission file. The example exports six columns for diagnostics only.

```sh
out=$(mktemp -d)
uv run --locked --no-sync python docs/benchmarks/development276/fetch.py "$out" --only fermi
uv run --locked --no-sync python examples/fermi_flags.py "$out/fermi-w448.fits" "$out/stock.fits"
uv run --locked --no-sync python -m rastropy --scope fits-bits --audit \
    examples/fermi_flags.py "$out/fermi-w448.fits" "$out/fast.fits"
cmp "$out/stock.fits" "$out/fast.fits"
```

## When conversion happens

* With `from rastropy.table import Table, QTable` the local readers
  enable bit conversion automatically for `format="fits"` or automatic
  format detection. With the original Astropy table classes, put the
  read inside the scope. Other fields keep their existing behavior.
* Enclose initial field access, any edits and the update-mode flush
  or close. A field already in the record cache returns the same object.
  Exiting the scope restores bindings. Existing array edits and file
  writes persist, including the usual update-mode behavior on exceptions.
* The scope temporarily changes two private module bindings. Enter and
  exit on the main thread in a synchronous block. Avoid concurrent edits
  to a file, array or binding. Other threads use the original conversions.
* Set `RASTROPY_DISABLE_ACCELERATION=1` before running or use
  `with rastropy.use_backend("astropy"):` to force reference behavior.

## Input domain

The adapter targets Astropy 7.2.4 and NumPy 2.4.6 or 2.5.5. The
[measurements](benchmarks/development288/REPORT.md) use NumPy 2.5.5.
It handles 8–4,096 bits per field on nonempty tables. For 2–7 bits
it requires at least 256 rows. Single-bit and empty columns stay in
Astropy. Upper limits per field are 16,777,216 rows and 268,435,456
logical values. Ordinary two-dimensional uint8 storage must have
contiguous bytes within each row and a positive, nonoverlapping row
stride. Logical arrays must be dense C-order Boolean or, during
construction, canonical 0/1 bytes. The buffers must be separate and
the target writable. Subclasses, noncanonical Boolean representations,
unsupported layouts and out-of-range calls delegate. Logical `L` columns
and variable-length descriptors retain their original converters.

See the [parity argument, checks and open limits](benchmarks/development288/PROOF.md)
and [study protocol](benchmarks/development288/METHOD.md).
