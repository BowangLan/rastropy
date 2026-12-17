# Unit parsing on real FITS products and in the Kepler-69 notebook

Each ratio is the median of within-round wall time ratios. Numbers in parentheses
are paired 95% bootstrap intervals. A ratio above one favors the new scope.
Times are arm medians. Their quotient can differ from the paired result.

## Notebook on one logical CPU

Eight measured rounds. Current uses transit search, clipping, binning and unit parsing.
Previous omits the unit scope on the same build. Stock and control use Astropy.
Only the full elapsed clock can contribute to the Lightkurve vote.

| Clock | Stock s | Current s | Stock / current | Stock / control | Decision |
|---|---:|---:|---:|---:|---|
| Full Kepler-69 notebook | 34.0885 | 19.0087 | 1.801× (1.779–1.807) | 1.001× (0.994–1.005) | Gain |
| Load light curves · cell 8 | 1.2716 | 1.2271 | 1.027× (0.990–1.066) | 1.004× (0.997–1.013) | Inconclusive |
| Transit search · cells 15 and 32 | 17.1823 | 2.7015 | 6.361× (6.306–6.419) | 1.000× (0.999–1.002) | Gain |

### Contribution of unit parsing

| Clock | Previous s | Current s | Previous / current | Decision |
|---|---:|---:|---:|---|
| Full Kepler-69 notebook | 19.0154 | 19.0087 | 0.999× (0.985–1.011) | Inconclusive |
| Load light curves · cell 8 | 1.2345 | 1.2271 | 1.001× (0.962–1.035) | Inconclusive |
| Transit search · cells 15 and 32 | 2.7181 | 2.7015 | 1.003× (0.996–1.013) | Inconclusive |

Every pair matched on the selected observations in 17 cells, including nine plots.
The current validation run recorded 108 generic parses, three suggestion searches
and 150 same-registry repeats. All 153 underlying unknown expressions went
through the reference grammar. All visits restored the original methods.
The earlier reference digest differs across runs. Equivalence across hosts is open.

### What would reaching 100× require?

The time budget is one hundredth of each stock visit. In a hypothetical
calculation, remove the complete loading and transit search cells from
each current visit and hold every other cost fixed. Compare the remainder
with that round's budget. The calculation assumes fixed costs.

Median budget **0.341 s**. Median remaining time **15.035 s**. The remaining time spans 43.1–44.4 times the budget.

Median seconds by clock. Cell groups are disjoint. Medians need not add up.

| Clock | Stock | Current |
|---|---:|---:|
| Launch, checks and work outside cell timers | 8.2772 | 8.3777 |
| Imports and plotting setup | 0.0276 | 0.0287 |
| Load light curves | 1.2716 | 1.2271 |
| Stitch and flatten | 0.9064 | 1.0090 |
| Searches | 17.1823 | 2.7015 |
| Other cells including diagnostics and plotting | 6.3664 | 5.6189 |

## FITS reads and isolated operations

Twelve measured rounds. Each operation includes entering and leaving the scope.
The file cases count rows. The other cases count calls, including repeats.

| Operation | Count | Warnings | Stock ms | Current ms | Stock / current | Stock / control | Decision |
|---|---:|---:|---:|---:|---:|---:|---|
| Read one Kepler file | 1,639 | 9 | 23.236 | 20.867 | 1.118× (1.095–1.135) | 0.996× (0.960–1.016) | Gain |
| Read eight Kepler files | 31,446 | 72 | 183.602 | 160.268 | 1.147× (1.137–1.158) | 0.992× (0.982–1.013) | Gain |
| Read all 17 Kepler files | 69,302 | 153 | 387.660 | 340.465 | 1.147× (1.120–1.158) | 0.992× (0.980–1.008) | Gain |
| Read DR12Q · 546,856 rows | 546,856 | 21 | 84.396 | 83.519 | 1.006× (0.985–1.040) | 1.005× (0.970–1.013) | Inconclusive |
| Kepler FITS unit strings | 306 | 0 | 49.797 | 5.439 | 9.129× (9.020–9.366) | 1.001× (0.991–1.021) | Gain |
| Public Unit literals | 102 | 0 | 67.705 | 8.405 | 8.025× (7.756–8.092) | 1.001× (0.963–1.010) | Gain |
| Recognized literals | 2,816 | 0 | 153.344 | 88.107 | 1.739× (1.724–1.762) | 1.001× (0.992–1.011) | Gain |

All 39 visits matched the seven stock observation hashes. The default unit
registry rejected 14 of the 102 source literals with matching ValueErrors.
The recognized sample contains the other 88 calls repeated 32 times.
The 306 nonempty Kepler units come from these same files. Their cost is
already included in table reads. The SDSS validation reached the native
suggestion filter once. No table or isolated call earns a project vote.

### CPU cost and memory

Median process CPU time summed over seven operations per visit. Peak resident
memory is the median worker high-water mark including startup and output checks.

| Arm | CPU s | Peak MiB |
|---|---:|---:|
| stock | 0.9516 | 199.2 |
| control | 0.9524 | 199.8 |
| current | 0.7058 | 202.6 |

## Run provenance

* [kepler](kepler.json) ran on AMD EPYC 9V74 80-Core Processor with Python 3.12.16.
* [tables](tables.json) ran on AMD EPYC 7763 64-Core Processor with Python 3.12.16.

[Measured commit](https://github.com/BowangLan/rastropy/tree/12278a06d96f08132df250e26a05e3b818fc6f0c) · [Method](METHOD.md) · [Proof limits](PROOF.md) · [Checksums](pins.json)
