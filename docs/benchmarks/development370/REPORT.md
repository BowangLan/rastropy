# How long does it take to read FITS metadata?

[Charts](README.md) · [Protocol](METHOD.md) · [Parity](PROOF.md)
· [Measured source](https://github.com/BowangLan/rastropy/tree/3f769106ff29aa28e45a9f6fc4bf229b14418da1) · [Hosted run](https://github.com/BowangLan/rastropy/actions/runs/50613718422)

Each row times the complete task on all named local files. Astropy
**getheader** opens the file for each header. Astropy **open** uses
one HDU list per file. Both Rastropy methods keep the first approach's
calls. **Scan** moves the card scan to Rust inside the normal Astropy
open. **Direct** reads the required header blocks in Rust, then creates
the editable Astropy objects. None of the approaches keeps headers
between invocations.

Host · INTEL(R) XEON(R) PLATINUM 8573C · one logical CPU · Linux x86-64 · Python
3.12.16 · Astropy 7.2.4 · NumPy 2.5.5 · Rust release build.

The speedup is the median of 48 within-round ratios, with a paired
95% bootstrap interval. Elapsed and CPU medians in milliseconds refer
to one whole invocation. Each of the four approaches has an independent
repeat. Withhold a comparison if either repeat interval leaves 0.95–1.05.
A gain needs a median above 1.05 and a lower endpoint above 1.
A slowdown needs a median below 0.95 and an upper endpoint below 1.
A 100× result requires a lower endpoint of at least 100. Peak memory
in MiB includes imports, preparation and checks in each worker.

## JWST · NIRSpec exposures · 30 headers

[Raw visits](jwst.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · getheader | 31.656 | 31.426 | 1.007× [1.003548, 1.011674] |
| Astropy · open | 20.036 | 20.010 | 1.001× [0.997564, 1.006027] |
| Rastropy · scan | 22.863 | 23.014 | 0.995× [0.991671, 0.997941] |
| Rastropy · direct | 5.430 | 5.467 | 0.996× [0.989713, 1.001162] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · getheader | Rastropy · direct | 5.853× [5.815349, 5.883192] | Faster | No |
| Astropy · getheader | Rastropy · scan | 1.383× [1.379942, 1.387587] | Faster | No |
| Astropy · getheader | Astropy · open | 1.583× [1.576836, 1.585551] | Faster | No |
| Astropy · open | Rastropy · direct | 3.695× [3.688073, 3.702696] | Faster | No |
| Astropy · open | Rastropy · scan | 0.876× [0.872304, 0.880042] | Slower | No |
| Rastropy · scan | Rastropy · direct | 4.220× [4.203058, 4.230243] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · getheader | 31.654 | 31.427 | 87.094 | 85.941 |
| Astropy · open | 20.040 | 20.005 | 87.035 | 87.062 |
| Rastropy · scan | 22.866 | 23.017 | 89.297 | 87.402 |
| Rastropy · direct | 5.434 | 5.471 | 87.406 | 87.434 |

## Hubble · COS exposures · 16 headers

[Raw visits](hst.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · getheader | 20.937 | 21.037 | 0.998× [0.994368, 1.001031] |
| Astropy · open | 14.236 | 14.113 | 1.008× [1.005422, 1.012997] |
| Rastropy · scan | 15.415 | 15.275 | 1.007× [0.999560, 1.013924] |
| Rastropy · direct | 4.847 | 4.836 | 1.002× [0.997056, 1.005172] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · getheader | Rastropy · direct | 4.343× [4.320246, 4.353524] | Faster | No |
| Astropy · getheader | Rastropy · scan | 1.363× [1.354146, 1.366010] | Faster | No |
| Astropy · getheader | Astropy · open | 1.472× [1.466392, 1.478028] | Faster | No |
| Astropy · open | Rastropy · direct | 2.945× [2.931403, 2.956901] | Faster | No |
| Astropy · open | Rastropy · scan | 0.923× [0.918636, 0.928570] | Slower | No |
| Rastropy · scan | Rastropy · direct | 3.179× [3.169861, 3.190911] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · getheader | 20.945 | 21.042 | 87.078 | 86.027 |
| Astropy · open | 14.237 | 14.117 | 87.133 | 87.129 |
| Rastropy · scan | 15.419 | 15.279 | 89.285 | 87.465 |
| Rastropy · direct | 4.850 | 4.839 | 87.445 | 87.234 |

## Legacy Survey · DR9 · 4 headers

[Raw visits](legacy.json) · 3 invocations per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · getheader | 3.610 | 3.607 | 0.998× [0.993096, 1.005495] |
| Astropy · open | 2.532 | 2.546 | 0.996× [0.991973, 0.999181] |
| Rastropy · scan | 3.146 | 3.140 | 1.000× [0.994117, 1.002957] |
| Rastropy · direct | 1.000 | 0.994 | 1.005× [1.000327, 1.009578] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · getheader | Rastropy · direct | 3.613× [3.589673, 3.620723] | Faster | No |
| Astropy · getheader | Rastropy · scan | 1.148× [1.142327, 1.151196] | Faster | No |
| Astropy · getheader | Astropy · open | 1.421× [1.417696, 1.425540] | Faster | No |
| Astropy · open | Rastropy · direct | 2.536× [2.523031, 2.554681] | Faster | No |
| Astropy · open | Rastropy · scan | 0.806× [0.801869, 0.811912] | Slower | No |
| Rastropy · scan | Rastropy · direct | 3.146× [3.135387, 3.155112] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · getheader | 3.612 | 3.609 | 85.855 | 85.801 |
| Astropy · open | 2.534 | 2.548 | 85.957 | 86.004 |
| Rastropy · scan | 3.148 | 3.141 | 87.363 | 87.980 |
| Rastropy · direct | 1.002 | 0.996 | 87.820 | 88.090 |

## SDSS · DR16 quasars · 4 headers

[Raw visits](sdss.json) · 3 invocations per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · getheader | 3.250 | 3.261 | 0.996× [0.990794, 1.002501] |
| Astropy · open | 2.716 | 2.738 | 0.992× [0.990752, 0.995028] |
| Rastropy · scan | 2.770 | 2.776 | 0.999× [0.995474, 1.004010] |
| Rastropy · direct | 0.855 | 0.838 | 1.019× [1.010137, 1.024244] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · getheader | Rastropy · direct | 3.816× [3.781694, 3.837575] | Faster | No |
| Astropy · getheader | Rastropy · scan | 1.175× [1.168860, 1.179470] | Faster | No |
| Astropy · getheader | Astropy · open | 1.196× [1.191227, 1.200863] | Faster | No |
| Astropy · open | Rastropy · direct | 3.183× [3.171290, 3.200936] | Faster | No |
| Astropy · open | Rastropy · scan | 0.981× [0.975872, 0.987852] | Inconclusive | No |
| Rastropy · scan | Rastropy · direct | 3.245× [3.227498, 3.285468] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · getheader | 3.252 | 3.264 | 87.133 | 85.793 |
| Astropy · open | 2.718 | 2.740 | 87.145 | 87.016 |
| Rastropy · scan | 2.773 | 2.779 | 89.320 | 87.453 |
| Rastropy · direct | 0.856 | 0.840 | 87.484 | 87.273 |

## List Hubble exposures · 8 exposures

[Raw visits](cos.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · getheader | 39.249 | 39.282 | 0.999× [0.997239, 1.000687] |
| Astropy · open | 22.336 | 22.370 | 0.999× [0.995092, 1.003524] |
| Rastropy · scan | 30.231 | 30.127 | 1.004× [0.997844, 1.007451] |
| Rastropy · direct | 15.287 | 15.334 | 0.996× [0.990494, 1.001499] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · getheader | Rastropy · direct | 2.576× [2.568677, 2.581009] | Faster | No |
| Astropy · getheader | Rastropy · scan | 1.299× [1.295014, 1.303421] | Faster | No |
| Astropy · getheader | Astropy · open | 1.756× [1.748652, 1.764610] | Faster | No |
| Astropy · open | Rastropy · direct | 1.463× [1.460099, 1.470383] | Faster | No |
| Astropy · open | Rastropy · scan | 0.740× [0.737729, 0.741668] | Slower | No |
| Rastropy · scan | Rastropy · direct | 1.978× [1.974136, 1.985929] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · getheader | 39.253 | 39.285 | 87.027 | 85.996 |
| Astropy · open | 22.340 | 22.372 | 86.902 | 87.141 |
| Rastropy · scan | 30.243 | 30.132 | 89.289 | 87.320 |
| Rastropy · direct | 15.292 | 15.338 | 87.414 | 87.375 |

## Read catalog schemas · 409 columns

[Raw visits](schema.json) · 1 invocation per visit

| Method | Median ms | Repeat ms | First / repeat |
|---|---:|---:|---:|
| Astropy · getheader | 14.391 | 14.441 | 0.996× [0.992082, 0.999611] |
| Astropy · open | 14.470 | 14.494 | 0.998× [0.995378, 1.001745] |
| Rastropy · scan | 13.343 | 13.319 | 1.001× [0.996015, 1.006838] |
| Rastropy · direct | 10.417 | 10.321 | 1.009× [1.004682, 1.011973] |

| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |
|---|---|---:|---|---|
| Astropy · getheader | Rastropy · direct | 1.382× [1.375747, 1.385030] | Faster | No |
| Astropy · getheader | Rastropy · scan | 1.077× [1.072991, 1.081230] | Faster | No |
| Astropy · getheader | Astropy · open | 0.994× [0.989934, 0.996584] | Inconclusive | No |
| Astropy · open | Rastropy · direct | 1.393× [1.383983, 1.397016] | Faster | No |
| Astropy · open | Rastropy · scan | 1.084× [1.079066, 1.091286] | Faster | No |
| Rastropy · scan | Rastropy · direct | 1.279× [1.273903, 1.285516] | Faster | No |

| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |
|---|---:|---:|---:|---:|
| Astropy · getheader | 14.395 | 14.445 | 85.902 | 85.988 |
| Astropy · open | 14.474 | 14.497 | 85.746 | 85.738 |
| Rastropy · scan | 13.346 | 13.322 | 87.449 | 88.152 |
| Rastropy · direct | 10.421 | 10.326 | 88.020 | 88.055 |

[Binary and record identifiers](pins.json) · [Verification](verify.py)
· [Example](../../../examples/fits_exposure_inventory.py)

These tests describe warm local metadata access. The last two also
measure processing the metadata, including the COS association table
reads or 409 names and formats. No task reads a full image or loads
the survey columns. These measurements add no vote to the
[project comparison](../../workflow-timings.md).
