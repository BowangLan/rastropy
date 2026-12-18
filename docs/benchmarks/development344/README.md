# How fast is RegionNDMap.copy()?

[Interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development344/compare.html) · [Results](REPORT.md) · [Reproduce](METHOD.md) · [Parity and limits](PROOF.md)

For **16,384** calls to `RegionNDMap.copy()`, time fell from **4.743 s**
with Gammapy and Astropy to **3.131 s** with Rastropy. That’s **1.53×**
as fast (95% interval 1.50–1.61×). The previous copy settings took
**3.928 s**, so the map option alone gave **1.27×** (1.24–1.34×).

<picture>
  <source media="(max-width: 640px)" srcset="copies-mobile.svg">
  <img src="copies.svg" alt="Gammapy with Astropy, earlier Rastropy and Rastropy with map copies. 256 copies 1.51×, 2,048 copies 1.53×, 16,384 copies 1.53×.">
</picture>

Gammapy calls Python’s `deepcopy` to duplicate the map geometry.
Rust copies the sky region and numeric energy axis together. Python
finishes the geometry and Gammapy still constructs the map.
**Prior** already accelerates sky projections and region slicing.

```python
import rastropy

original = counts.copy()
with rastropy.accelerate_gammapy_regions(maps=True), rastropy.accelerate_wcs_copies():
    accelerated = counts.copy()
```

The example copies a Gammapy count map from one energy bin. Each batch
cycles over the same four H.E.S.S. observations. Shorter bars mean less
time. The scale resets on each row. Reading the input files and warming
the projection cache happen before the standalone timer starts.

## Full spectrum analysis

The H.E.S.S. Crab spectrum tutorial ran **9.90× as fast** with Rastropy
(95% interval 9.68–10.26×). All 107 statements took **96.08 s** with
Gammapy and Astropy, **9.74 s** with the earlier Rastropy settings and
**9.61 s** with map copies enabled.
The map option alone had **no clear effect** on the full analysis
(1.015×, 95% interval 0.999–1.024×).

<picture>
  <source media="(max-width: 640px)" srcset="tutorial-mobile.svg">
  <img src="tutorial.svg" alt="Gammapy with Astropy, earlier Rastropy and Rastropy with map copies. Full tutorial 9.90×, Both estimators 15.94×, Energy slices 1.01×.">
</picture>

The full analysis includes file access, model fitting, the two flux
estimators and their 41 energy selections. The previous scopes also
accelerate sensitivity, covariance and spectral fits. Only the option
`maps=True` changes between the two Rastropy bars. The solver, likelihood
and tutorial statements are the same. See [the timed code](worker.py).

The 41 energy selections inside the two estimators took **22% more time**
with the map option than with the earlier settings (0.819×, 95% interval
0.786–0.884×). The option stays off by default. If energy selection
dominates your work, keep `maps=False`.

Compare within a row. Speedups use the median of eight within-host
ratios, which can differ from dividing the two displayed median times.
The [full report](REPORT.md) also shows the repeat control, CPU times
and memory usage. The map batches do not count as extra projects.
