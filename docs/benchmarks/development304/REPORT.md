# WCS construction and image workflows

[Study design](METHOD.md) · [Interactive results](results.html) · [Parity and limits](PROOF.md)

Times are medians in milliseconds. The ratios use paired elapsed times from
12 rounds, with 95% bootstrap intervals in brackets. The repeat arm runs
stock Astropy again. A larger ratio favors the accelerated path.

## Time per constructor

| Case | Stock | Scoped | Stock / scoped | Stock / repeat | Decision |
|---|---:|---:|---:|---:|---|
| [Kepler · TAN](kepler.json) | 0.939 | 0.217 | 4.336× [4.309, 4.479] | 1.015× [0.998, 1.032] | Gain |
| [2MASS · SIN](tiles.json) | 2.696 | 0.535 | 5.035× [5.022, 5.049] | 1.001× [0.993, 1.002] | Gain |
| [TESS · TAN-SIP](tess.json) | 8.286 | 0.807 | 10.230× [10.064, 10.308] | 1.001× [0.998, 1.006] | Gain |
| [TESS · serialized TAN-SIP](raw.json) | 4.287 | 0.504 | 8.484× [8.451, 8.614] | 0.996× [0.991, 1.010] | Gain |

## Time per complete operation

| Case | Stock | Scoped | Stock / scoped | Stock / repeat | Decision |
|---|---:|---:|---:|---:|---|
| [TESS · 10 FITS images to ECSV](export.json) | 164.655 | 60.184 | 2.733× [2.728, 2.749] | 1.001× [0.998, 1.003] | Gain |
| [M17 · complete eight-tile mosaic](mosaic.json) | 13094.360 | 5256.299 | 2.476× [2.467, 2.491] | 1.000× [0.996, 1.005] | Gain |

The existing mapping and sampling scope took 5458.708 ms. Adding header preparation measured 1.040× [1.036, 1.047] against that baseline (inconclusive). The total M17 speedup includes all three operations. Only M17 replays a selected project. The TESS export includes opening each file and writing 80 corners to ECSV. It leaves the image pixels unread.

## Replication before the final two guards

The first campaign used the same inputs and timing protocol with a different binary.
The final version checks time-pixel bounds and the presence of alternate axes.

| Case | Stock / scoped | Stock / repeat | Decision |
|---|---:|---:|---|
| [Kepler · TAN](first/kepler.json) | 4.390× [4.374, 4.404] | 0.990× [0.988, 1.003] | Gain |
| [2MASS · SIN](first/tiles.json) | 5.104× [5.075, 5.134] | 0.999× [0.993, 1.002] | Gain |
| [TESS · TAN-SIP](first/tess.json) | 9.378× [9.309, 9.415] | 0.993× [0.991, 1.007] | Gain |
| [TESS · serialized TAN-SIP](first/raw.json) | 9.803× [9.754, 9.834] | 1.001× [0.995, 1.007] | Gain |
| [TESS · 10 FITS images to ECSV](first/export.json) | 2.715× [2.688, 2.727] | 0.998× [0.984, 1.002] | Gain |
| [M17 · complete eight-tile mosaic](first/mosaic.json) | 2.285× [2.274, 2.299] | 1.000× [0.994, 1.006] | Gain |

For the earlier M17 job the incremental ratio was 1.030× [1.026, 1.039] (inconclusive).
All six reference records also matched between campaigns.

## Resources on the final version

CPU milliseconds use the same units per call or complete operation. Peak RSS
is the largest observed value including setup, across all arms.

| Case | Processor | Stock CPU | Scoped CPU | Peak MiB |
|---|---|---:|---:|---:|
| Kepler · TAN | AMD EPYC 9V45 96-Core Processor | 0.939 | 0.217 | 82.5 |
| 2MASS · SIN | AMD EPYC 9V74 80-Core Processor | 2.696 | 0.535 | 86.2 |
| TESS · TAN-SIP | AMD EPYC 7763 64-Core Processor | 8.286 | 0.807 | 111.4 |
| TESS · serialized TAN-SIP | AMD EPYC 9V45 96-Core Processor | 4.287 | 0.504 | 113.4 |
| TESS · 10 FITS images to ECSV | Intel(R) Xeon(R) 6975P-C | 164.646 | 60.183 | 113.7 |
| M17 · complete eight-tile mosaic | AMD EPYC 9V74 80-Core Processor | 13081.874 | 8095.313 | 790.9 |

The verifier checks 494 visits counting warm-ups across both campaigns. [Five jobs](https://github.com/BowangLan/rastropy/actions/runs/50105093210) at [1807536](https://github.com/BowangLan/rastropy/tree/18075365bc480605573279a42371a60e17b8c100) · [M17](https://github.com/BowangLan/rastropy/actions/runs/50106184733) at [da37724](https://github.com/BowangLan/rastropy/tree/da37724b8800895a599e0324ccb302de1576158b) · [Earlier run](https://github.com/BowangLan/rastropy/actions/runs/50104035278) at [8cf6ad2](https://github.com/BowangLan/rastropy/tree/8cf6ad2199904c65f9acc9a6c583cdb1c6b03353) · [Main checksums](pins.json) · [Earlier checksums](first/pins.json).
