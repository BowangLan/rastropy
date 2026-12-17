# Parsing compound units and FITS headers

Enable the scope once around a group of reads or conversions. Existing
Astropy imports keep working.

```python
from astropy import units as u
from rastropy import accelerate_unit_parsing, capture_dispatch

with capture_dispatch() as calls, accelerate_unit_parsing():
    flux = u.Unit("1e-17 erg / (Angstrom cm2 s)")
    assert flux.is_equivalent(u.erg / (u.s * u.cm**2 * u.Angstrom))
    for _ in range(2):
        value = u.Unit("pixels", format="fits", parse_strict="silent")
        assert isinstance(value, u.UnrecognizedUnit)
print(calls)
```

For a script that reads tables with `Table.read`, use the same command
line as before and add the scope to the launcher.

```sh
uv run python -m rastropy --scope unit-parsing --audit analysis.py
```

The audit counts compound expressions under `units.parse`. Rust recognizes
a limited grammar of products, integer powers, division and scales.
Astropy performs the actual unit arithmetic. Simple registered names
can bypass the parser and produce no dispatch record.

When a FITS file contains an unknown spelling, even silent parsing may
ask for suggestions. Under `units.suggest` a `character bound` means
Rust discarded impossible matches before Astropy ranked the remaining
names. A `same registry` hit reuses suggestion text within the scope.
Repeated warnings and exceptions are still produced by Astropy. Prefer
`parse_strict="raise"` when an unrecognized unit must stop the analysis.
A suggestion does not change the meaning of the input.

## Limits

Use Astropy 7.2.4 on the main thread. Avoid changing hooks or running
concurrent tasks during the scope. The private format methods change
temporarily and are restored on exit, including after exceptions.
`with rastropy.use_backend("astropy"):` or the environment setting
`RASTROPY_DISABLE_ACCELERATION=1` selects the original behavior.
Custom units, fractional exponents and unsupported formats can go through
Astropy. Changes to enabled names between calls are respected. There is
no cache of parsed units.

In the [paired study](benchmarks/development299/REPORT.md), reading 17
Kepler FITS tables took 340 ms with the scope and 388 ms without it.
The SDSS read and the incremental effect on the full Lightkurve notebook
were inconclusive.

Read the [contract and proof obligations](benchmarks/development299/PROOF.md)
for exact limits and the [experiment design](benchmarks/development299/METHOD.md)
for the workloads. The [survey of downstream callers](benchmarks/development229/SURVEY.md)
found 233 direct `Unit` call sites across seven of ten packages. This
counts source occurrences. It cannot tell us how frequently an astronomer
runs those lines.
