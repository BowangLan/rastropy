# ZTF decimal positions in Astropy and Rastropy

[Charts and calls](README.md) · [Run design](METHOD.md) · [Parity limits](PROOF.md) ·
[Code](https://github.com/BowangLan/rastropy/commit/41b8eb1fd0656686da36aa2a20b863c1273e7734) ·
[Hosted run](https://github.com/BowangLan/rastropy/actions/runs/50254710669)

Times are medians in milliseconds. Ratios are medians within paired
rounds with 95% bootstrap intervals. Each size ran on its own runner.
The second stock process checks repeatability. A noisy repeat means its
ratio interval extends outside 0.95 to 1.05. The main charts use wall time.
The two clocks cover overlapping work. The file job includes the constructor.
Numeric Astropy loads the file as numbers and uses the original SkyCoord.

## SkyCoord · wall time

| Positions | Rounds | Astropy | Repeat | Rastropy | Speedup | Astropy / repeat |
|---:|---:|---:|---:|---:|---:|---:|
| [8,192](medium.json) | 16 | 308.849 | 309.575 | 6.927 | 44.367× [43.986, 45.182] | 0.993× [0.992, 0.999] |
| [65,536](large.json) | 12 | 2,541.306 | 2,554.421 | 38.094 | 66.429× [65.790, 67.221] | 0.997× [0.988, 1.012] |
| [262,144](super.json) | 8 | 17,181.751 | 17,123.613 | 231.512 | 74.336× [73.329, 74.863] | 1.005× [0.998, 1.017] |

## File to file · wall time

| Positions | Rounds | Astropy | Repeat | Rastropy | Numeric Astropy | Speedup | Astropy / repeat |
|---:|---:|---:|---:|---:|---:|---:|---:|
| [8,192](medium.json) | 16 | 319.551 | 320.135 | 17.749 | 11.097 | 17.972× [17.749, 18.105] | 0.993× [0.992, 0.999] |
| [65,536](large.json) | 12 | 2,603.049 | 2,616.201 | 99.246 | 68.811 | 26.145× [26.024, 26.451] | 0.997× [0.988, 1.012] |
| [262,144](super.json) | 8 | 17,546.947 | 17,489.346 | 598.333 | 401.670 | 29.344× [28.975, 29.467] | 1.005× [0.998, 1.017] |

## SkyCoord · process time

| Positions | Rounds | Astropy | Repeat | Rastropy | Speedup | Astropy / repeat |
|---:|---:|---:|---:|---:|---:|---:|
| [8,192](medium.json) | 16 | 308.833 | 309.565 | 6.929 | 44.361× [43.981, 45.173] | 0.993× [0.991, 0.999] |
| [65,536](large.json) | 12 | 2,541.111 | 2,554.122 | 38.091 | 66.441× [65.805, 67.221] | 0.997× [0.988, 1.012] |
| [262,144](super.json) | 8 | 17,164.264 | 17,103.029 | 231.496 | 74.280× [73.316, 74.804] | 1.006× [0.998, 1.017] |

## File to file · process time

| Positions | Rounds | Astropy | Repeat | Rastropy | Numeric Astropy | Speedup | Astropy / repeat |
|---:|---:|---:|---:|---:|---:|---:|---:|
| [8,192](medium.json) | 16 | 319.532 | 320.121 | 17.746 | 11.094 | 17.972× [17.750, 18.119] | 0.993× [0.992, 0.999] |
| [65,536](large.json) | 12 | 2,602.848 | 2,615.854 | 99.221 | 68.809 | 26.146× [26.033, 26.451] | 0.997× [0.988, 1.012] |
| [262,144](super.json) | 8 | 17,531.609 | 17,468.477 | 598.301 | 401.655 | 29.321× [28.974, 29.429] | 1.005× [0.998, 1.017] |

## Median process peak RSS in MiB

The process high-water mark can include memory inherited from the launcher.
The repeated 362 MiB values may reflect that floor. Avoid interpreting these
peaks as incremental memory costs of the constructor.

| Positions | Astropy | Repeat | Rastropy | Numeric Astropy | CPU |
|---:|---:|---:|---:|---:|---|
| 8,192 | 362.0 | 362.0 | 362.0 | 362.0 | AMD EPYC 9V74 80-Core Processor |
| 65,536 | 362.0 | 362.0 | 362.0 | 362.0 | Intel(R) Xeon(R) 6975P-C |
| 262,144 | 474.3 | 474.3 | 361.6 | 361.6 | AMD EPYC 7763 64-Core Processor |
