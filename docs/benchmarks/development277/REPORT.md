# UTC shifts on Fermi LAT photon data

Each section uses its own Astropy controls. The GitHub runs use
separate machines. Direct comparison of times across runs cannot
isolate the effect of either change. The [study guide](README.md)
explains how to read these results and the schedule checks.

## Shared duration row

Each timed photon tier includes
the FITS read, conversion, window grid and selection. The [protocol](METHOD.md)
defines the clocks and controls. Each timed case uses eight matched rounds.

### Elapsed time

Medians in seconds. The previous and current scopes use the same extension.
The last column counts native UTC additions and subtractions in one separate
audit process. It excludes other accelerated operations.

| Workload | Stock | Control | Prior | Current | UTC shifts |
|---|---:|---:|---:|---:|---:|
| 100,000 photons | 0.17242 | 0.17140 | 0.03670 | 0.03206 | 6 |
| 1,000,000 photons | 1.55535 | 1.55613 | 0.22229 | 0.19599 | 34 |
| 3,776,789 photons | 5.77362 | 5.77512 | 0.79863 | 0.69788 | 118 |

### Ratios of medians

The first three ratios divide stock elapsed time by the named arm.
The last divides prior by current to isolate the change in the adapter.
An unstable stock control overrides the performance decision. The
intervals use 10,000 paired bootstrap samples without multiplicity adjustment.

| Workload | Comparison | Ratio | 95% interval | Decision |
|---|---|---:|---:|---|
| 100,000 photons | Stock control | 1.006× | 0.996–1.009 | Stable |
| 100,000 photons | Prior scope | 4.698× | 4.605–4.748 | Gain |
| 100,000 photons | Current scope | 5.379× | 5.272–5.462 | Gain |
| 100,000 photons | Prior / current | 1.145× | 1.127–1.168 | Gain |
| 1,000,000 photons | Stock control | 0.999× | 0.990–1.006 | Stable |
| 1,000,000 photons | Prior scope | 6.997× | 6.888–7.062 | Gain |
| 1,000,000 photons | Current scope | 7.936× | 7.837–8.033 | Gain |
| 1,000,000 photons | Prior / current | 1.134× | 1.120–1.158 | Gain |
| 3,776,789 photons | Stock control | 1.000× | 0.994–1.007 | Stable |
| 3,776,789 photons | Prior scope | 7.229× | 7.201–7.308 | Gain |
| 3,776,789 photons | Current scope | 8.273× | 8.203–8.308 | Gain |
| 3,776,789 photons | Prior / current | 1.144× | 1.129–1.150 | Gain |

### Checks

* 100,000 photons yielded 99,063 complete one-minute windows.
* 1,000,000 photons yielded 976,073 complete one-minute windows.
* 3,776,789 photons yielded 3,685,073 complete one-minute windows.

All stock, control, prior and current records matched the selected
outputs. Each mask matched the calculation in mission elapsed seconds.
These cases carry no additional project weight.

## Resources

Maximum process RSS in MiB across timed runs, including validation.

| Workload | Stock | Control | Prior | Current |
|---|---:|---:|---:|---:|
| 100,000 photons | 119.9336 | 119.9961 | 114.9141 | 112.7969 |
| 1,000,000 photons | 217.7070 | 217.6445 | 217.6953 | 217.6641 |
| 3,776,789 photons | 477.3594 | 477.5703 | 545.6133 | 544.9531 |

Median process CPU seconds for the photon calculation only.

| Workload | Stock | Control | Prior | Current |
|---|---:|---:|---:|---:|
| 100,000 photons | 0.1724 | 0.1714 | 0.0367 | 0.0321 |
| 1,000,000 photons | 1.5552 | 1.5559 | 0.2223 | 0.1960 |
| 3,776,789 photons | 5.7724 | 5.7744 | 0.7986 | 0.6978 |

INTEL(R) XEON(R) PLATINUM 8573C, CPU 0, Python 3.12.16, Astropy 7.2.4,
NumPy 2.5.5 and Astroplan 0.10.1. Revision `0ee713c00db01384cd0b30ee90b0ee62cf98743a`.
Extension SHA-256 `6751a7934af188efab71e923717e2af60514c0261c2f85b199a60750f73be067`.

## Per-cell duration splits

Each timed photon tier includes
the FITS read, conversion, window grid and selection. The [protocol](METHOD.md)
defines the clocks and controls. Each timed case uses eight matched rounds.

### Elapsed time

Medians in seconds. The previous and current scopes use the same extension.
The last column counts native UTC additions and subtractions in one separate
audit process. It excludes other accelerated operations.

| Workload | Stock | Control | Prior | Current | UTC shifts |
|---|---:|---:|---:|---:|---:|
| 100,000 photons | 0.12599 | 0.12593 | 0.02736 | 0.03122 | 6 |
| 1,000,000 photons | 1.12108 | 1.12075 | 0.16405 | 0.21916 | 34 |
| 3,776,789 photons | 4.18373 | 4.18110 | 0.58340 | 0.79438 | 118 |

### Ratios of medians

The first three ratios divide stock elapsed time by the named arm.
The last divides prior by current to isolate the change in the adapter.
An unstable stock control overrides the performance decision. The
intervals use 10,000 paired bootstrap samples without multiplicity adjustment.

| Workload | Comparison | Ratio | 95% interval | Decision |
|---|---|---:|---:|---|
| 100,000 photons | Stock control | 1.000× | 0.998–1.004 | Stable |
| 100,000 photons | Prior scope | 4.604× | 4.570–4.619 | Gain |
| 100,000 photons | Current scope | 4.035× | 4.027–4.047 | Gain |
| 100,000 photons | Prior / current | 0.876× | 0.875–0.884 | Regression |
| 1,000,000 photons | Stock control | 1.000× | 0.997–1.003 | Stable |
| 1,000,000 photons | Prior scope | 6.834× | 6.814–6.878 | Gain |
| 1,000,000 photons | Current scope | 5.115× | 5.105–5.140 | Gain |
| 1,000,000 photons | Prior / current | 0.749× | 0.745–0.751 | Regression |
| 3,776,789 photons | Stock control | 1.001× | 0.997–1.002 | Stable |
| 3,776,789 photons | Prior scope | 7.171× | 7.156–7.203 | Gain |
| 3,776,789 photons | Current scope | 5.267× | 5.256–5.286 | Gain |
| 3,776,789 photons | Prior / current | 0.734× | 0.732–0.736 | Regression |

### Checks

* 100,000 photons yielded 99,063 complete one-minute windows.
* 1,000,000 photons yielded 976,073 complete one-minute windows.
* 3,776,789 photons yielded 3,685,073 complete one-minute windows.

All stock, control, prior and current records matched the selected
outputs. Each mask matched the calculation in mission elapsed seconds.
These cases carry no additional project weight.

## Resources

Maximum process RSS in MiB across timed runs, including validation.

| Workload | Stock | Control | Prior | Current |
|---|---:|---:|---:|---:|
| 100,000 photons | 120.4570 | 120.4727 | 115.3750 | 113.4883 |
| 1,000,000 photons | 218.2656 | 218.4453 | 218.2461 | 218.3203 |
| 3,776,789 photons | 478.2812 | 478.3008 | 546.3633 | 545.5312 |

Median process CPU seconds for the photon calculation only.

| Workload | Stock | Control | Prior | Current |
|---|---:|---:|---:|---:|
| 100,000 photons | 0.1260 | 0.1259 | 0.0274 | 0.0312 |
| 1,000,000 photons | 1.1210 | 1.1207 | 0.1640 | 0.2190 |
| 3,776,789 photons | 4.1835 | 4.1809 | 0.5834 | 0.7943 |

Intel(R) Xeon(R) 6975P-C, CPU 0, Python 3.12.16, Astropy 7.2.4,
NumPy 2.5.5 and Astroplan 0.10.1. Revision `e78654ab8b31d28f46db71ad8470412726fd7a44`.
Extension SHA-256 `a6b9a91bcb22fdc7189c014744ecc901186bc44f46ca47e6f6cd7061f6743c8c`.

## Interrupted local run

Each timed photon tier includes
the FITS read, conversion, window grid and selection. The [protocol](METHOD.md)
defines the clocks and controls. Each timed case uses eight matched rounds.

### Elapsed time

Medians in seconds. The previous and current scopes use the same extension.
The last column counts native UTC additions and subtractions in one separate
audit process. It excludes other accelerated operations.

| Workload | Stock | Control | Prior | Current | UTC shifts |
|---|---:|---:|---:|---:|---:|
| 100,000 photons | 2.10399 | 3.47440 | 1.69641 | 0.77126 | 6 |

### Ratios of medians

The first three ratios divide stock elapsed time by the named arm.
The last divides prior by current to isolate the change in the adapter.
An unstable stock control overrides the performance decision. The
intervals use 10,000 paired bootstrap samples without multiplicity adjustment.

| Workload | Comparison | Ratio | 95% interval | Decision |
|---|---|---:|---:|---|
| 100,000 photons | Stock control | 0.606× | 0.314–1.672 | Inconclusive |
| 100,000 photons | Prior scope | 1.240× | 0.565–2.474 | Inconclusive |
| 100,000 photons | Current scope | 2.728× | 1.023–8.343 | Inconclusive |
| 100,000 photons | Prior / current | 2.200× | 0.779–5.190 | Inconclusive |

### Checks

* 100,000 photons yielded 99,063 complete one-minute windows.

All stock, control, prior and current records matched the selected
outputs. Each mask matched the calculation in mission elapsed seconds.
These cases carry no additional project weight.

## Resources

Maximum process RSS in MiB across timed runs, including validation.

| Workload | Stock | Control | Prior | Current |
|---|---:|---:|---:|---:|
| 100,000 photons | 112.3633 | 112.5156 | 106.1211 | 104.8945 |

Median process CPU seconds for the photon calculation only.

| Workload | Stock | Control | Prior | Current |
|---|---:|---:|---:|---:|
| 100,000 photons | 0.6212 | 0.6280 | 0.2353 | 0.1657 |

AMD EPYC Processor (with IBPB), CPU 1, Python 3.12.16, Astropy 7.2.4,
NumPy 2.5.5 and Astroplan 0.10.1. Revision `78dfc1441ddc2d1b8b2d1034e21f25a8e9c31df3`.
Extension SHA-256 `2c8fa542eab84a653156c0118d4f9dc9182186b0b8f8f2b64eee48c08db8ecc7`.

## Scheduling checks

The diagnostic run was separate from the historical parity check.
It has no speed result. Differences are field names at the top level
after matching plot curves and normalizing target order.

| Tutorial | Changed fields from historical stock | Changed fields within runner |
|---|---|---|
| Original | None | None |
| Adapted | schedules | None |
