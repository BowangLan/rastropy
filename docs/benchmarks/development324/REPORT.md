# Catalog text measurements

[Charts and calls](README.md) · [ZTF design](METHOD.md) · [SDSS design](SDSS.md) ·
[Parity](PROOF.md) · [ZTF run](https://github.com/BowangLan/rastropy/actions/runs/50258026522) ·
[SDSS run](https://github.com/BowangLan/rastropy/actions/runs/50259038024)

Times are medians in milliseconds. Each ratio uses paired rounds with
a 95% bootstrap interval. Speedup compares original Astropy with the
current Rust build. Prior/current compares the previous Rust build with
the current build on the same machine. The independent Astropy repeat
checks noise. A ratio interval outside 0.95–1.05 on that check withholds
speedups. Compare within rows. Each job used a separate runner.

The two ZTF timers overlap. The file job includes the constructor. Numeric
means NumPy reads both columns and stock Astropy handles the coordinates.
The SDSS job starts with strings already in memory. Fixed means NumPy
extracts digits at known offsets for this specific designation layout.

## Wall time

### ZTF · SkyCoord

| Positions | Rounds | Astropy | Repeat | Prior | Current | Speedup | Prior/current | Astropy/repeat |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [8,192](medium.json) | 20 | 289.992 | 290.571 | 5.626 | 4.431 | 65.480× [65.090, 65.923] | 1.270× [1.262, 1.273] | 1.002× [0.994, 1.007] |
| [65,536](large.json) | 10 | 2,873.953 | 2,856.848 | 43.227 | 28.983 | 99.726× [96.286, 100.316] | 1.499× [1.444, 1.529] | 1.012× [0.981, 1.021] |
| [262,144](super.json) | 10 | 17,244.505 | 17,353.681 | 231.206 | 161.755 | 106.929× [104.549, 107.370] | 1.429× [1.402, 1.440] | 0.993× [0.989, 0.999] |

### ZTF · File to file

| Positions | Rounds | Astropy | Repeat | Prior | Current | Numeric | Speedup | Prior/current | Astropy/repeat |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [8,192](medium.json) | 20 | 298.792 | 299.664 | 14.484 | 13.347 | 9.406 | 22.328× [22.173, 22.536] | 1.085× [1.080, 1.088] | 1.002× [0.993, 1.006] |
| [65,536](large.json) | 10 | 2,942.180 | 2,925.107 | 110.170 | 96.428 | 75.602 | 30.249× [29.761, 30.583] | 1.141× [1.105, 1.161] | 1.012× [0.981, 1.021] |
| [262,144](super.json) | 10 | 17,613.809 | 17,722.370 | 600.406 | 531.544 | 401.887 | 33.172× [32.479, 33.386] | 1.125× [1.110, 1.136] | 0.993× [0.989, 1.000] |

### SDSS · Galactic latitude selection

| Names | Rounds | Astropy | Repeat | Current | Fixed | Speedup | Astropy/repeat |
|---:|---:|---:|---:|---:|---:|---:|---:|
| [105,783](sdss.json) | 12 | 10,117.081 | 10,108.881 | 101.829 | 39.489 | 100.315× [98.656, 101.172] | 0.999× [0.990, 1.015] |

## Process time

### ZTF · SkyCoord

| Positions | Rounds | Astropy | Repeat | Prior | Current | Speedup | Prior/current | Astropy/repeat |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [8,192](medium.json) | 20 | 289.985 | 290.556 | 5.626 | 4.431 | 65.479× [65.085, 65.921] | 1.270× [1.263, 1.273] | 1.002× [0.994, 1.007] |
| [65,536](large.json) | 10 | 2,873.739 | 2,855.378 | 43.208 | 28.983 | 99.716× [96.302, 100.305] | 1.498× [1.444, 1.528] | 1.012× [0.981, 1.021] |
| [262,144](super.json) | 10 | 17,238.732 | 17,338.402 | 231.168 | 161.741 | 106.899× [104.514, 107.375] | 1.429× [1.402, 1.440] | 0.993× [0.990, 1.000] |

### ZTF · File to file

| Positions | Rounds | Astropy | Repeat | Prior | Current | Numeric | Speedup | Prior/current | Astropy/repeat |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [8,192](medium.json) | 20 | 298.783 | 299.357 | 14.483 | 13.341 | 9.405 | 22.329× [22.235, 22.537] | 1.084× [1.080, 1.088] | 1.002× [0.994, 1.006] |
| [65,536](large.json) | 10 | 2,941.952 | 2,923.615 | 110.155 | 96.422 | 75.601 | 30.248× [29.764, 30.582] | 1.141× [1.105, 1.161] | 1.012× [0.981, 1.021] |
| [262,144](super.json) | 10 | 17,607.850 | 17,706.811 | 600.348 | 531.507 | 401.847 | 33.163× [32.473, 33.370] | 1.125× [1.111, 1.136] | 0.993× [0.990, 1.000] |

### SDSS · Galactic latitude selection

| Names | Rounds | Astropy | Repeat | Current | Fixed | Speedup | Astropy/repeat |
|---:|---:|---:|---:|---:|---:|---:|---:|
| [105,783](sdss.json) | 12 | 10,115.981 | 10,102.087 | 101.823 | 39.482 | 100.314× [98.650, 101.113] | 1.000× [0.991, 1.015] |

## Median process peak RSS in MiB

Includes startup, priming and validation. Dashes mark unmeasured configurations.

| Sample | Astropy | Repeat | Prior | Current | Numeric or fixed | CPU |
|---|---:|---:|---:|---:|---:|---|
| ZTF 8,192 | 88.5 | 88.5 | 84.6 | 84.5 | 82.3 | Intel(R) Xeon(R) 6975P-C |
| ZTF 65,536 | 173.4 | 173.3 | 101.5 | 92.9 | 85.5 | Intel(R) Xeon(R) 6973P-C |
| ZTF 262,144 | 475.6 | 475.5 | 155.9 | 134.0 | 109.3 | Intel(R) Xeon(R) Platinum 8370C CPU @ 2.80GHz |
| SDSS | 232.0 | 231.9 | — | 99.3 | 104.8 | AMD EPYC 7763 64-Core Processor |
