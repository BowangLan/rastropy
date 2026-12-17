# Kepler time index measurements

Times are medians in milliseconds. Each ratio is the median of 12 paired
wall-time ratios with a 95% bootstrap interval. Each case used one CPU
on a separate runner. The prepared catalogs overlap. Rows measure
related operations and add no votes to the project workflow count.

## Retrieval and export

| Task | Stock | Scoped | Stock / scoped | Stock / repeat | Decision |
|---|---:|---:|---:|---:|---|
| [661 events · 5 quarters](medium.json) | 856.285 | 3.391 | 252.709× [247.936, 253.682] | 1.000× [0.998, 1.002] | At least 100× |
| [2,088 events · 17 quarters](large.json) | 2615.776 | 10.636 | 245.964× [231.240, 273.547] | 0.999× [0.996, 1.003] | At least 100× |
| [1,024 keys · 16.8M simulated rows](super.json) | 1805.651 | 6.019 | 300.235× [293.066, 301.482] | 1.000× [0.995, 1.003] | At least 100× |
| [465 desaturation windows](windows.json) | 785.442 | 20.823 | 37.183× [36.730, 37.778] | 0.998× [0.992, 1.010] | Gain |
| [17 FITS files to ECSV](export.json) | 1955.276 | 98.983 | 19.730× [19.212, 20.240] | 1.008× [0.994, 1.017] | Gain |

When the bit mask already identifies the rows, direct selection took 76.138 ms including FITS input and ECSV output. Direct / scoped was 0.781× [0.760, 0.799]. All export arms wrote identical files.

## Time per constructor

| Task | Stock | Scoped | Stock / scoped | Stock / repeat | Decision |
|---|---:|---:|---:|---:|---|
| [Kepler · Sampled](sampled.json) | 6.588 | 1.248 | 5.269× [5.126, 5.344] | 1.000× [0.996, 1.004] | Gain |
| [Kepler · Binned](binned.json) | 6.769 | 0.826 | 8.231× [7.916, 8.369] | 1.003× [0.995, 1.019] | Gain |
| [1.05M ordered simulated rows](million.json) | 126.797 | 23.312 | 5.449× [5.415, 5.462] | 1.004× [0.996, 1.010] | Gain |
| [1.05M shuffled simulated rows](shuffled.json) | 183.858 | 184.066 | 0.999× [0.993, 1.003] | 1.000× [0.997, 1.008] | Inconclusive |

## Resources

Times below are process CPU milliseconds per operation. Peak RSS is the
highest shared process reading across all arms, including setup.

| Case | Processor | Stock CPU | Scoped CPU | Peak MiB |
|---|---|---:|---:|---:|
| 661 events · 5 quarters | INTEL(R) XEON(R) PLATINUM 8573C | 856.219 | 3.395 | 82.1 |
| 2,088 events · 17 quarters | AMD EPYC 9V74 80-Core Processor | 2615.527 | 10.642 | 94.0 |
| 1,024 keys · 16.8M simulated rows | AMD EPYC 9V74 80-Core Processor | 1805.467 | 6.022 | 1244.3 |
| 465 desaturation windows | AMD EPYC 9V45 96-Core Processor | 785.380 | 20.828 | 90.8 |
| 17 FITS files to ECSV | AMD EPYC 9V45 96-Core Processor | 1955.069 | 98.974 | 99.2 |
| Kepler · Sampled | Intel(R) Xeon(R) 6973P-C | 6.587 | 1.249 | 125.9 |
| Kepler · Binned | AMD EPYC 9V45 96-Core Processor | 6.768 | 0.826 | 128.4 |
| 1.05M ordered simulated rows | INTEL(R) XEON(R) PLATINUM 8573C | 126.790 | 23.315 | 239.7 |
| 1.05M shuffled simulated rows | Intel(R) Xeon(R) 6975P-C | 183.852 | 184.059 | 240.3 |

The verifier checks 364 visits including discarded warm-ups. [Retrieval run](https://github.com/BowangLan/rastropy/actions/runs/50089055172) at [c38b5ab](https://github.com/BowangLan/rastropy/tree/c38b5abb645333a6242be19ae69f70e15dea0907) · [Constructor run](https://github.com/BowangLan/rastropy/actions/runs/50090960030) at [5b06e3b](https://github.com/BowangLan/rastropy/tree/5b06e3b84f0e07027c11cc87489db9669dc4fb36). The export measurement predates native order checking. No combined speedup is inferred. See [retrieval](METHOD.md), [construction](ORDER.md), [checksums](pins.json) and [parity limits](PROOF.md).
