# Which eclipses do the variability cuts hide?

Searching beyond the initial cuts **recovered four more of the 64
shallow injections**, increasing the count from 5 to 9. Astropy and
Rastropy agreed on every recovery. The extra searches took 36.12
CPU minutes with Rastropy. In the unaltered observations the extra
searches produced **one lead**. Its dimming did not recur strongly
enough to pass the test on later data.

[Explore each star](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/eclipse_selection/compare.html)
· [Results and uncertainty](REPORT.md) · [Study plan](METHOD.md)
· [Data and reproduction](RUN.md) · [Record audit](ANALYSIS.md)

## Recovering a known signal

We selected 64 candidate white dwarfs from Gaia DR2 **before testing
variability**. We added one simulated eclipse train per source to
measured ZTF light curves, varying its depth across three searches.
Depth is relative to each star’s median reported magnitude error.
Each square represents one star. The order stays fixed across
depths, with 32 stars per line. Dots mark extra recoveries.

<picture>
  <source media="(max-width: 640px)" srcset="recoveries-mobile.svg">
  <img src="recoveries.svg" alt="At depths 2, 4 and 8 times the reported error, the screened search recovered 5, 19 and 35. The full search recovered 9, 21 and 36. At depth 4 with a limiting magnitude the counts were 17 and 19.">
</picture>

A hit requires the **first** highest peak within one frequency step
of the injection and all final cuts. We kept the full frequency
range, duration grids and spacing of the [Keller et al. experiment](../eclipse_grid/METHOD.md).
We counted successes at each depth separately. Matching a tied period
or a harmonic cannot turn a miss into a hit.

* At the shallowest depth, 47 more searches recovered four more
  signals. The gain was **6.25 percentage points** with a paired
  95% bootstrap interval of 1.56 to 12.50 points on these stars.
* The gains at 4× and 8× were two and one recoveries. Both intervals
  include zero. At 4× a separate hard magnitude limit removed 265
  discovery measurements, left one source ineligible and cost two hits.
* All recoveries occurred among the 44 stars with at least ten discovery
  exposures overlapping the simulated eclipse, including partial
  overlaps. This pattern in one sample cannot establish a minimum
  observation count for other searches.

## Look at one of the two extra recoveries at 4×

Save [the offline explorer](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/eclipse_selection/compare.html)
and open the HTML file. It starts at **source 13**, Gaia DR2
`2204523944734015488`. With a simulated 54-second eclipse, the
variance ratio was only 1.296 against a cutoff of 1.5. The full
search found a period of 0.0695144592 days, 0.25 frequency steps
from the injected value. Switch between the fitted and injected
periods to see which observations overlap.

The same injected signal passed the fixed-phase test in **1,395
later observations**. Twenty-four fell inside the predicted window.
The rotation tail was 0.000204 against a threshold of 0.05/64.
This is an injection in both windows. Switch to **Observed** to see
the original photometry. These numbers provide no evidence of an
actual eclipse in this star.

The search used 23,462 observations and reserved 54,190 from
2020–23. The unaltered sample yielded one lead after the final cuts,
Gaia DR2 `1621838406122355072`. Its rotation tail was 0.340. There
were no leads in one within-filter shuffle per star. The real labels
are unknown and shuffling can destroy correlated noise. Neither
outcome estimates survey yield or a false-positive rate. Many injected
hits could never meet the strict later test given the
[dates and window widths](../PHASE.md).

## What did the extra searches cost?

<picture>
  <source media="(max-width: 640px)" srcset="cost-mobile.svg">
  <img src="cost.svg" alt="Full searches used 5.82 to 5.95 CPU hours with Astropy and 0.76 to 0.91 with Rastropy across six cases. The observed sample used 5.95 and 0.84 hours respectively.">
</picture>

The figures sum **one visit per implementation and case**, including
grid creation, scope entry, both searches, mask extraction and scope
exit. They exclude I/O and follow-up. Read the [cost table](REPORT.md)
for elapsed time and memory. The [CSV experiment](../eclipse_budget/README.md)
measures the cost of reading, selecting, searching and writing results
on the original observations with repeats. The [33 known binaries](../bls_screen/README.md)
have a separate repeated speed comparison.

## What exactly agreed?

Both implementations searched **4,731,207,631 trial periods** across
383 eligible pairs. The initial [native-only run](completion/README.md)
stopped on source 19. We retained the completed pairs, then measured
the six missing cases with the public fallback enabled. The public
scope ran Rust on **759 of 766** bands and sent seven entire bands
back to Astropy. All those costs are included.

We compared the full defined periodogram fields, peak indices, masks,
inputs and restoration of the Astropy binding. At 14,528 trials with
no valid box, Astropy returns negative-infinite power and leaves six
other fields undefined. We check the period and power at those indices,
with no assertion about the undefined bytes. Delegated results test
fallback behavior. They establish nothing about Rust’s arithmetic.
Agreement here is empirical. See the [record audit](ANALYSIS.md) for
what can be independently reconstructed.

[One row per source and case](stars.csv) · [Each band and execution path](bands.csv)
· [Input selection](selection.json) · [Original and supplementary jobs](records.json)
· [Gaia and ZTF data credits](METHOD.md#data-credit)

To rebuild the figures from recorded data without network access,
run this in a [prepared checkout](../../../README.md#install-with-uv).

```sh
uv run --locked --no-sync python -m docs.benchmarks.eclipse_selection.charts --check
```

The [full audit](ANALYSIS.md#record-audit) also reconstructs the
grids and refits all compressed ties and no-fit indices.
