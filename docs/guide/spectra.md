# Gamma-ray spectra with Gammapy

[Rastropy](../../README.md) · [All guides](README.md) · [Time these calls locally](../benchmarks.md#make-a-local-comparison)

## A full fit to the Crab Nebula

### Where did Gammapy save time?

The full H.E.S.S. Crab spectrum tutorial took **100.79 s with Gammapy
and Astropy** and **9.87 s with Rastropy**. That’s **10.21× as fast**
across eight hosts (95% interval 9.44–10.77×). **Prior** shows the same
Rastropy build with Minuit batching off.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development351/tutorial-mobile.svg">
  <img src="../benchmarks/development351/tutorial.svg" alt="Gammapy with Astropy, prior Rastropy and Rastropy with Minuit batching. Full tutorial 10.21×, both estimators 16.47×, 132 Minuit fits 8.78×, energy slices 0.94× with no clear gain.">
</picture>

The two estimators include all 132 fits and 41 energy slices. Turning
on batching reduced fit time from **1.310 s to 1.131 s** (1.18× as fast
as Prior). The full tutorial gained only **1.5%** over Prior, below the
study’s 5% threshold. Energy slicing showed no clear gain over stock.

**What changed in `fit.optimize()`?** Gammapy evaluates each observation
separately. At each eligible trial value, Rastropy sends all observations
through [Rust](../../rust/src/wstat.rs) together, keeping each spectrum’s mask
and summation order. Minuit still picks the next value. Use a fresh
fitter and fresh spectra for each run because fitting changes the model.

This example uses four synthetic spectra from the repository.

```python
from gammapy.modeling import Fit
from examples.gammapy_minuit import observations
import rastropy

fit, spectra = Fit(), observations()
original = fit.optimize(datasets=spectra)

fit, spectra = Fit(), observations()
with (
    rastropy.accelerate_gammapy_covariance(shared_model=True),
    rastropy.accelerate_gammapy_fits(minuit_batch=True),
):
    accelerated = fit.optimize(datasets=spectra)
```

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development351/fits-mobile.svg">
  <img src="../benchmarks/development351/fits.svg" alt="Standalone Fit.optimize with 27 energy bins. Rastropy was 6.46× as fast on 4 spectra, 5.29× on 32 spectra and 6.01× on 256 spectra.">
</picture>

The timed standalone fits use four observed spectra and repeat them for
the larger sizes. At 256 spectra, one fit took **4.341 s** with Gammapy
and Astropy, **0.808 s** with Rastropy’s earlier WStat and covariance
options, and **0.722 s** with batching. These timings include scope costs.

[Run the example](../scripts.md#fitting-a-shared-source-normalization) ·
[Switch baselines](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development351/compare.html) ·
[See all timings](../benchmarks/development351/REPORT.md) ·
[Check parity and limitations](../benchmarks/development351/PROOF.md)

<details>
<summary>Earlier comparison of Gammapy map copies</summary>

The H.E.S.S. Crab spectrum tutorial ran **9.90× as fast** with Rastropy
(95% interval 9.68–10.26×). All 107 statements took **96.08 s** with
Gammapy and Astropy, **9.74 s** with the earlier Rastropy settings and
**9.61 s** with map copies enabled.
The map option alone had **no clear effect** on the full analysis
(1.015×, 95% interval 0.999–1.024×).

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development344/tutorial-mobile.svg">
  <img src="../benchmarks/development344/tutorial.svg" alt="Gammapy with Astropy, earlier Rastropy and Rastropy with map copies. Full tutorial 9.90×, Both estimators 15.94×, Energy slices 1.01×.">
</picture>

The 41 energy selections inside the two estimators took **22% more time**
with the map option than with the earlier settings (0.819×, 95% interval
0.786–0.884×). The option stays off by default. If energy selection
dominates your work, keep `maps=False`.

**What changed in `RegionNDMap.copy()`?** Gammapy copies each map’s
geometry with Python. [Rust](../../rust/src/region_copy.rs) now copies the
sky region and energy axis together. Gammapy still builds the result.

```python
import rastropy

original = counts.copy()
with rastropy.accelerate_gammapy_regions(maps=True), rastropy.accelerate_wcs_copies():
    accelerated = counts.copy()
```

For **16,384** calls to `RegionNDMap.copy()`, time fell from **4.743 s**
with Gammapy and Astropy to **3.131 s** with Rastropy. That’s **1.53×**
as fast (95% interval 1.50–1.61×). The previous copy settings took
**3.928 s**, so the map option alone gave **1.27×** (1.24–1.34×).

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development344/copies-mobile.svg">
  <img src="../benchmarks/development344/copies.svg" alt="Gammapy with Astropy, earlier Rastropy and Rastropy with map copies. 256 copies 1.51×, 2,048 copies 1.53×, 16,384 copies 1.53×.">
</picture>

The batches repeat four observed count maps. They measure copy volume
separately from the full analysis. [Switch baselines](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development344/compare.html) ·
[See all timings](../benchmarks/development344/REPORT.md) · [Review the checks](../benchmarks/development344/PROOF.md)

</details>

<details>
<summary>Earlier measurement of sky region copies</summary>

The [Crab spectrum tutorial](../benchmarks/development338/README.md)
took **103.00 s with Gammapy and Astropy** and **10.73 s with Rastropy**.
Across eight hosts the median paired speedup was **9.47×**
(95% interval 9.22–9.81×). The two flux estimators accounted for
95.28 s of the original run. They took 6.43 s with Rastropy.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development338/tutorial-mobile.svg">
  <img src="../benchmarks/development338/tutorial.svg" alt="Gammapy with Astropy, previous Rastropy and Rastropy with region copies. The full tutorial ran 9.47× as fast as Gammapy, both estimators together 14.81× and their 41 energy selections 1.13×.">
</picture>

**Gammapy** selects the energy bins and copies each sky region with
Python. **Prior** already speeds up spectrum fitting, sensitivity
searches and covariance. **Rastropy** adds [Rust copies of sky regions](../../rust/src/region_copy.rs).
Gammapy still builds the geometry and Astropy handles the angles.

The 41 energy selections took 1.63 s with Gammapy, 2.33 s with Prior
and 1.49 s with region copies. That’s **1.53× as fast as Prior** for
selection. Across the full tutorial the added option gave 1.04×,
below the study’s 5% threshold. To try this option on its own, keep
the original call and wrap it in a scope.

```python
import rastropy

original = datasets.slice_by_energy(low, high)
with rastropy.accelerate_gammapy_regions():
    accelerated = datasets.slice_by_energy(low, high)
```

[Run a small example](../scripts.md#selecting-energy-bands-from-sky-regions) ·
[Compare 4, 16 and 64 spectra](../benchmarks/development338/README.md#selecting-27-energy-bins) ·
[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development338/compare.html) ·
[See the parity checks](../benchmarks/development338/PROOF.md)

</details>

<details>
<summary>Earlier measurement of batched WStat</summary>

The [batching study](../benchmarks/development337/README.md) measured
9.27× for the full tutorial, 14.19× for both estimators, 14.40× for
the original bins and 13.89× for the regrouped bins relative to stock.
With `batch=True`, Rust combines four observations for a shared
normalization. Batching alone gave 1.028× over the preceding scopes.
[Try a normalization scan](../scripts.md#scanning-a-shared-source-normalization).

</details>

<details>
<summary>Earlier measurement of joint fitting alone</summary>

In the [earlier study](../benchmarks/development333/README.md),
the full tutorial took 109.53 s with Gammapy and 12.30 s with Rastropy
(8.98×). The joint fit ran 6.36× as fast as stock. Adding `joint=True`
to the previous scopes improved the fit **3.67×** and the whole tutorial
**1.10×** on those hosts. [Try the 13-point index scan](../scripts.md#joint-spectrum-fits).

</details>
