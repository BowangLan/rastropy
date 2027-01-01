# Check your own light curve against Astropy

[Back to Rastropy](../README.md) · [Read or download the verifier](../examples/verify_light_curve.py)

Test one Gaussian Bayesian Blocks fit or one fast Box Least Squares (BLS) search.
The script runs stock Astropy first, before importing Rastropy, then repeats
the call on fresh copies of the same arrays. A match requires a recorded Rust
call and identical output bytes. An Astropy fallback gets a separate result.

For example, start with one short, representative segment from a notebook.
The Astropy reference can take quadratic time for Bayesian Blocks. Both BLS
results must fit in memory.

## Save the inputs you actually use

Use finite one-dimensional NumPy `float64` arrays in consistent units.
Resolve masks, units and time scales in your analysis before exporting.
The script does no filtering, sorting, resampling or detrending. Use a
new filename for each export because `np.savez` overwrites existing files.

**Bayesian Blocks** needs strictly increasing times, measurements and
positive standard errors of equal length. This check uses `fitness="measures"`.

```python
import numpy as np

np.savez("curve.npz", t=time, y=flux, dy=flux_error)
```

**BLS** needs your actual period grid and trial durations. Use the same
time unit for all three time arrays. Omit `dy` for an unweighted fit.
All durations must be positive and shorter than the shortest trial period.

```python
import numpy as np

np.savez("search.npz", t=time, y=flux, dy=flux_error, periods=periods, durations=durations)
```

## Run locally

Save [verify_light_curve.py](../examples/verify_light_curve.py) beside the
NPZ file. Run the command for your method. With uv, the script requests the
[PyPI 0.13.0 release](https://pypi.org/project/rastropy/0.13.0/) in an isolated
environment. The first run may download dependencies. The observations stay local.

```sh
uv run --no-build --python 3.12 verify_light_curve.py blocks curve.npz --p0 0.05
uv run --no-build --python 3.12 verify_light_curve.py bls search.npz --objective likelihood --oversample 10
```

For depth signal-to-noise use `--objective snr`. To check the versions in
your own environment, use its Python directly, for example
`python verify_light_curve.py blocks curve.npz`. This needs no network
connection once Astropy, NumPy and Rastropy are installed.

## Read the JSON result

| Status | Exit | Meaning |
|---|---:|---|
| `matched` | 0 | Rust ran. All boundaries or all eight BLS arrays agreed exactly in type, shape, dtype and values. |
| `fallback` | 3 | Results agreed, but Astropy did the work both times. See `route` for the reason. |
| `mismatch` | 1 | Check `field` and, for a value difference, the first differing zero-based `index`. Keep using Astropy while investigating. |
| `inconclusive` | 1 | A result was nonfinite. If a trial has no fit, the verifier stops at power before reading undefined fields. |
| `error` | 1 | A warning, exception or missing dispatch prevented verification. Check the local error output. |

Invalid arguments or inputs exit with 2 before comparison. For a negative
control, prefix the same command with `RASTROPY_DISABLE_ACCELERATION=1`.
A previously matched curve should now report `fallback`.

A match covers the exported arrays, options and local build only. It does
not measure speed or establish whether the fitted signal is astrophysical.
For timing, see [how to compare a repeatable script](profile.md#measure-a-repeatable-script).

To [report a problem](https://github.com/BowangLan/rastropy/issues/new),
review the JSON first. It includes versions, a native binary fingerprint,
platform, counts and settings, without the input path or observed values.
Keep private data and local error messages out of public issues. If possible,
include a small public or synthetic example that reproduces the discrepancy.
