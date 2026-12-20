# Astropy vs. Rastropy on SDSS redshifts

[Interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development366/compare.html) ·
[Timings and confidence intervals](REPORT.md) · [Input selection](METHOD.md) ·
[What is verified](PROOF.md) · [Full script](../../../examples/sdss_cosmic_time.py)

For **1,158,118 spectra**, the complete FITS job fell from **15.731 s
to 1.452 s** on one CPU. That saved 14.278 s. The same script reads the
catalog, filters redshifts, constructs the model, runs three calculations
and writes a new table with the original record identifiers. Every output
file matched byte for byte.

<picture>
  <source media="(max-width: 640px)" srcset="overview-mobile.svg">
  <img src="overview.svg" alt="DR16 superset speedups over Astropy. Full file 10.83×, three calculations 12.93×, lookback_time 17.91×, comoving_distance 8.95×, absorption_distance 12.44×.">
</picture>

Shorter bars mean less elapsed time. Each row has its own scale.
The method times are included in the calculation and file times.
Speedups are medians of paired ratios. The [offline chart](compare.html)
can show time saved, original repeats, explicit grouping, matching code and
95% intervals. Download it and open the saved HTML in a browser.

## What changes in the code?

The [Astropy methods](https://docs.astropy.org/en/stable/api/astropy.cosmology.LambdaCDM.html)
transform redshifts into a lookback time in Gyr, a line-of-sight comoving
distance in Mpc and a dimensionless absorption distance. On the tested
model, Astropy integrates individual redshifts with SciPy. The
[scope](../../../src/rastropy/_curved_distances.py) sends eligible vectors
to [Rust](../../../rust/src/curved_distance.rs). Astropy keeps the model
and unit handling. Rust reuses exact repeated inputs within one method
invocation. The next invocation starts with an empty cache.

```python
import numpy as np
from astropy.cosmology import LambdaCDM
import rastropy as rt

z = np.linspace(0.01, 5.0, 2048)  # Small example. The charts use survey data.

def evaluate(model):
    return model.lookback_time(z), model.comoving_distance(z), model.absorption_distance(z)

original = evaluate(LambdaCDM(70.0, 0.3, 0.65, Tcmb0=2.7255))
with rt.capture_dispatch() as calls, rt.accelerate_curved_distances():
    fast = evaluate(LambdaCDM(70.0, 0.3, 0.65, Tcmb0=2.7255))

for a, b in zip(original, fast, strict=True):
    assert type(a) is type(b) and getattr(a, "unit", None) == getattr(b, "unit", None)
    assert np.asarray(a).tobytes() == np.asarray(b).tobytes()
print(calls)
```

See the [model and redshift limits](PROOF.md#sufficient-conditions).
Unsupported calls stay in Astropy. The original file can also be run
with `uv run --locked python -m rastropy --scope curved-distances --audit`
followed by its name and arguments.

## How much do repeated values help?

These two runs select the **same 324,424 spectra** from the
[DR12Q superset](https://arxiv.org/abs/1608.06483). The visual redshifts
contain only 4,835 distinct values. The pipeline redshifts contain
316,538. The columns also differ in precision and distribution. The
comparison illustrates how input choice affects runtime. It cannot
isolate repetition as the sole cause of the difference.

<picture>
  <source media="(max-width: 640px)" srcset="matched-mobile.svg">
  <img src="matched.svg" alt="lookback_time sped up 490.29× on DR12 visual redshifts and 17.80× on the pipeline estimates for the same spectra. The corresponding FITS jobs sped up 50.77× and 10.66×.">
</picture>

An Astropy user can also group exact duplicates before integrating.
The **Grouped** bars include one `np.unique(z, return_inverse=True)`,
three original Astropy calls on distinct values and restoration of the
original order. Here are the full file jobs. The last two columns compare
Rastropy with each baseline separately.

| Input | Spectra | Astropy | Grouped | Rastropy | vs. Astropy | vs. Grouped |
|---|---:|---:|---:|---:|---:|---:|
| [DR12 prefix](standard.json) | 16,384 | 248 ms | 247 ms | 49 ms | 5.06× | 5.02× |
| [DR12 visual](visual.json) | 324,424 | 4.364 s | 152 ms | 86 ms | 50.77× | 1.76× |
| [DR12 pipeline](pipeline.json) | 324,424 | 4.379 s | 4.278 s | 411 ms | 10.66× | 10.41× |
| [DR16 main](large.json) | 750,140 | 10.268 s | 5.866 s | 666 ms | 15.38× | 8.87× |
| [DR16 superset](super.json) | 1,158,118 | 15.731 s | 15.204 s | 1.452 s | 10.83× | 10.50× |

<picture>
  <source media="(max-width: 640px)" srcset="job-mobile.svg">
  <img src="job.svg" alt="Median time for the five full jobs with direct Astropy, grouped Astropy and Rastropy. Explicit grouping helps most on the DR12 visual redshifts.">
</picture>

<details>
<summary>Compare all three calculations together and one at a time</summary>

The combined calculation includes the time to group and restore rows
in the Grouped arm. Each individual method compares the same full-length
input in Astropy and Rastropy.

<picture>
  <source media="(max-width: 640px)" srcset="calculate-mobile.svg">
  <img src="calculate.svg" alt="Three calculations together. Speedups over direct Astropy in sample order are 12.47×, 367.95×, 12.83×, 20.39× and 12.93×.">
</picture>
<picture>
  <source media="(max-width: 640px)" srcset="lookback_time-mobile.svg">
  <img src="lookback_time.svg" alt="Lookback times for the five catalogs. The largest gain, 490.29×, is for repeated DR12 visual redshifts.">
</picture>
<picture>
  <source media="(max-width: 640px)" srcset="comoving_distance-mobile.svg">
  <img src="comoving_distance.svg" alt="Comoving distance on all five samples. The DR12 visual case is 215.10× as fast.">
</picture>
<picture>
  <source media="(max-width: 640px)" srcset="absorption_distance-mobile.svg">
  <img src="absorption_distance.svg" alt="Absorption distance on all five samples. The DR12 visual case is 419.80× as fast.">
</picture>

</details>

## Verify the comparison

The [hosted run](https://github.com/BowangLan/rastropy/actions/runs/50599140839)
used one logical CPU, Astropy 7.2.4, NumPy 2.5.5 and SciPy 1.18.1.
The four workers ran 12 to 20 paired rounds per sample. All 304 timed
visits and 20 warm-ups matched the [reference](reference.jsonl). All
stock repeat intervals stayed inside the preselected 5% band. The
[decision rule](METHOD.md) requires a lower bound of at least 100 for
a 100× claim. **No complete file job reached 100×**. These catalog
experiments add no votes to the [ten-project comparison](../../workflow-timings.md).

From the repository root, use a checkout containing the
[measured commit](https://github.com/BowangLan/rastropy/tree/d622a4c5cda5bdbbf7ef3ff258113ca491698cbe)
for the Git source check. The remaining checks use the archived inputs
and measurements and need no catalog download.

```bash
study=docs/benchmarks/development366
export PYTHONPATH="$PWD/src:$PWD"
uv run --locked python -B "$study/verify.py" --git
uv run --locked python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked python -B "$study/charts.py" --check
node "$study/check_chart.mjs"
```

[Re-run the full benchmark](METHOD.md#reproduction) ·
[Review the assumptions and limits](PROOF.md) ·
[SDSS credit](https://www.sdss4.org/collaboration/citing-sdss/)
