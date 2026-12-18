# How fast is Astropy bootstrap on SDSS spectra?

[All times and intervals](REPORT.md) · [Design and cuts](METHOD.md) ·
[Correctness and limits](PROOF.md) · [Runnable example](../../../examples/sdss_bootstrap.py)

The original `astropy.stats.bootstrap` draws indices and calls a
statistic separately for each resample. With
`rastropy.accelerate_bootstrap()`, NumPy draws the same indices in
blocks. Rust processes the rows and can reuse the ordering of the
population for medians. The two calls below start at the same random
state. Use a one-dimensional array of finite float64 residuals as `x`.

```python
from astropy import stats
from astropy.utils import NumpyRNGContext
import numpy as np
import rastropy

with NumpyRNGContext(42):
    original = stats.bootstrap(x, bootnum=10000, bootfunc=np.std)
with NumpyRNGContext(42), rastropy.accelerate_bootstrap():
    accelerated = stats.bootstrap(x, bootnum=10000, bootfunc=np.std)
assert original.tobytes() == accelerated.tobytes()
```

## Small samples

Each call resamples 16 spectra with visual redshift in [4.7, 4.725).
The standard deviation took 171.138 ms with Astropy, 1.315 ms with
Rastropy and 1.460 ms with vectorized NumPy. This shows how much
the comparison depends on the starting implementation. For the median,
the stock repeat interval reached 1.054, above the cutoff of 1.05.
A dash marks an unstable repeat throughout this study.

<picture>
  <source media="(max-width: 640px)" srcset="../../../assets/bootstrap-small-mobile.svg">
  <img src="../../../assets/bootstrap-small.svg" alt="Standard deviation 129.81×, mean 78.29× and unstable median on 16 spectra.">
</picture>

## Larger samples

Each call makes 10,000 estimates. Compare within a row. The participating
runners have different CPUs, and the amount of random number generation
per replicate depends on the population size. For example, sampling
from 7,441 positions can require rejection draws. Sampling from 16 or
64 positions requires no rejection.

For the 7,441-spectrum mean, Astropy took 531.315 ms, Rastropy took
445.699 ms and vectorized NumPy took 437.506 ms. NumPy finished about
2% ahead of Rastropy here. For the median in the same bin, Rust could
reuse the ordering across resamples and ran 3.37× as fast as NumPy.

<picture>
  <source media="(max-width: 640px)" srcset="../../../assets/bootstrap-bins-mobile.svg">
  <img src="../../../assets/bootstrap-bins.svg" alt="Astropy and Rastropy times for standard deviation, mean and median on 64 and 7,441 spectra. Exact values are in the linked results table.">
</picture>

## From a FITS catalog to an ECSV file

The [SDSS example](../../../examples/sdss_bootstrap.py) reads the
546,856-row DR12Q superset and selects 7,441, 55,027 or 283,225
spectra. For each redshift bin it bootstraps 1,000 median redshift
differences and exports the observed median and two percentiles.
The complete job includes binning and file I/O. Its bins differ from
the smaller prepared samples above. The three file jobs measured
**2.10×, 2.40× and 3.18×**. On the largest cut the median time fell
from 10.75 seconds to 3.38 seconds. Peak worker memory was 198.9 MiB
on stock Astropy and 201.5 MiB on Rastropy.

<picture>
  <source media="(max-width: 640px)" srcset="../../../assets/bootstrap-files-mobile.svg">
  <img src="../../../assets/bootstrap-files.svg" alt="FITS to ECSV with accelerate_bootstrap. Speedups were 2.10× on 7,441 spectra, 2.40× on 55,027 spectra and 3.18× on 283,225 spectra.">
</picture>

This use of bootstrap medians follows the general approach of
[Horta et al. in their APOGEE abundance study](https://academic.oup.com/mnras/article/520/4/5671/6821315).
Here the measurements come from [SDSS DR12Q](https://www.sdss4.org/dr12/algorithms/boss-dr12-quasar-catalog/).
The percentile summaries assume resampling individual spectra makes
sense. Shared calibration errors and spatial dependence may require
a different design. This benchmark adds no votes to the
[ten-project comparison](../../workflow-mix.md).

## Reproduce the results

Use Linux x86-64 with uv, Rust and a fresh checkout. To verify the raw
records, independently replay their random streams and regenerate the
figures without the catalog, run these commands from the repository root.

```sh
uv sync --locked --python 3.12.16 --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
study=docs/benchmarks/development319
PYTHONPATH="$PWD" uv run --locked --no-sync python "$study/verify.py"
uv run --locked --no-sync python -m scripts.bootstrap_charts --check
uv run --locked --no-sync python -m scripts.compare_benchmarks --check
```

To check the scientific outputs against the published runs, fetch
the catalog and use the optional full replay. The verifier checks its
SHA-256 before starting the workers.

```sh
work=$(mktemp -d)
file="$work/Superset_DR12Q.fits"
curl --proto '=https' -fsSL https://dev-mirror.sdss.org/sas/dr12/boss/qso/DR12Q/Superset_DR12Q.fits -o "$file"
PYTHONPATH="$PWD" uv run --locked --no-sync python "$study/verify.py" --catalog "$file"
uv run --locked --no-sync python -m examples.sdss_bootstrap "$file" "$work/estimates.ecsv" --tier medium
uv run --locked --no-sync python -m rastropy --scope bootstrap --audit examples/sdss_bootstrap.py "$file" "$work/fast.ecsv" --tier medium
cmp "$work/estimates.ecsv" "$work/fast.ecsv"
```

For a new measurement use a separate checkout. The script creates an
environment without Rastropy for the three reference processes, builds
a release wheel, verifies its binary and loads it only in the accelerated
process. Each tier needs its own empty output directory. To measure
exactly the published sources, use commit
[70bb801](https://github.com/BowangLan/rastropy/commit/70bb8014ebd4212dc112bd63ff172261dd556e8d).

```sh
for tier in medium large super
do
  SDSS_SUPERSET="$file" bash "$study/measure.sh" "$work/$tier" "$tier"
done
```
