# When does the scalar Quantity option help?

The [common calls comparison](../development378/README.md) saw a
slowdown constructing 4,096 separate measurements with the collection
scope enabled. Keep that function, input order and size as the primary
example. Compare Astropy alone (`stock`), the existing context
`rt.accelerate_quantities()` (`prior`) and the same context with
`scalars=True` (`current`). Both contexts use the same wheel.
The other 12 examples explore the boundaries of this option and cost of
delegation. These cases add no votes to any project or API coverage count.

## Inputs and selection

[Survey code](survey.py) reads [pinned notebooks](../development368/revisions.txt)
and [ten source archives](../development229/packages.py) without executing
them. [Sites](sites.json) list project, file, source line, column, argument
form, syntax of first argument, literal value and unit spelling.
[Public examples](https://github.com/lightkurve/lightkurve/blob/v2.6.0/src/lightkurve/seismology/numax_estimators.py#L101-L124)
include frequency measurements. [Gammapy](https://github.com/gammapy/gammapy/blob/v2.2/gammapy/astro/population/spatial.py#L532-L537)
uses physical scales.

| Direct sites | Two positional | One positional only | One plus `unit=` | Other | Simple numeric literal in first three forms |
|---|---:|---:|---:|---:|---:|
| 8 in six notebooks | 5 | 2 | 1 | 0 | 4 |
| 498 in packages | 225 | 155 | 55 | 63 | 35 |

Retain all 38 numeric literals with a known unit or implicit default.
One requires a dynamic unit and is excluded. Seven involve compound
units handled by Astropy. Replaying the expressions isolates constructor
cost. It omits surrounding code, application state and runtime weights.
The 108-pass stress case keeps the same order and has 4,104 calls.

[Examples](../../../examples/quantity_scalars.py) also use the
[SDSS DR12Q superset](https://data.sdss.org/sas/dr12/boss/qso/DR12Q/Superset_DR12Q.fits).
Read native-endian columns in file order. Use the first 4,096 entries
for Python floats with `u.deg`, the text unit `"deg"`, float32 pipeline
redshifts, quality flags (`ZWARNING == 0`), arrays of five magnitudes,
collecting existing objects, and making objects then collecting them.
Use 65,536 entries for NumPy float64 positions and integer observing
days. For all 546,856 objects compare each implementation of two
distinct tasks separately.

* Open the FITS file, convert the RA column to a list of Python floats
  and make independent scalar quantities.
* Wrap a prepared NumPy column in one array-valued quantity.

The second task excludes reading and returns a different object.
The other tasks start with prepared inputs too. No rate for a whole
survey or population of astronomers follows from these cases.

## Measurements fixed before the hosted run

1. [Build](measure.sh) in release mode with uv and the lockfile. Pin to
   one logical CPU, one thread, warm local files, CPython 3.12.16,
   NumPy 2.5.5 and Astropy 7.2.4. No Rastropy import in stock workers.
2. [Six fresh processes](run.py) per case, two per method. Each has one
   traced warm-up. Then use the registered [schedule](study.py) with
   every worker in every position and each ordered pair adjacent once
   per block. Run 24 rounds for the file, 36 for 65,536 entries,
   72 for one literal pass and a single column, 48 otherwise.
   Time the entire function and scope entry and exit. Exclude setup,
   dispatch tracing, validation and disposal of outputs.
3. Check [input and output state](outcome.py) before accepting any time.
   Compare every value byte against the [isolated stock result](observed.jsonl)
   and independently read the FITS fields by byte offset. Check units,
   dtype, shape, strides, ownership, independent bases, flags, Python
   containers, warnings, stdout, routes in warm-up, and restoration of
   all monitored descriptors. [Negative controls](negative.py) perturb
   values, writeability and aliases. Record CPU and process high-water
   RSS, including allocations outside the timed call. See the
   [equivalence argument and gaps](PROOF.md).
4. Use median wall times and the median within-round ratio of the
   first workers. Bootstrap whole rounds 10,000 times with NumPy
   `default_rng(3792026)` and percentile limits 2.5 and 97.5. Withhold a
   comparison unless the interval for **both** method-to-repeat ratios
   is inside [0.95, 1.05]. Call it faster if the median exceeds 1.05
   and the lower limit exceeds 1, slower if below 0.95 and the upper
   limit is below 1. All other qualified results are inconclusive.
   These intervals measure variation within one run, with no adjustment
   for multiple comparisons or guarantee across machines.

## Reproduce

```bash
bash docs/benchmarks/development379/measure.sh /tmp/quantity-measurements
```

Use a fresh output path. Set `SCALARS_INPUTS` to a local directory
with the verified FITS file to skip downloading it. To audit the
source survey, use the [existing notebook and archive acquisition
instructions](../development378/METHOD.md) and compare the output of
`uv run --locked python -m docs.benchmarks.development379.survey NOTEBOOKS ARCHIVES`
with `sites.json`.
