# M17 with Rust color conversion

[Source](https://github.com/BowangLan/rastropy/tree/184191847acbbd9738496f0a87dc6f6a4cd30b4a) ·
[Hosted jobs](https://github.com/BowangLan/rastropy/actions/runs/50409873844) ·
[Protocol](METHOD.md) · [Correctness](PROOF.md)

The eight-tile job includes three coadds and three file exports. Their
clocks overlap the complete job. The smaller reductions include two
coadds and no exports. The initial Colorizer clock includes a first rendering import only in
the previous configuration. Use the preloaded comparison below for repeated
calls. This initial clock runs separately after
the original arrays and files have passed verification. Each size ran
on its own host with one logical CPU. All input files were local.

## Median elapsed seconds over eight rounds

Stock and repeat use unmodified Astropy, Reproject and Matplotlib.
For the reductions, previous uses the bounded WCS settings and current
adds image rendering. For the separate Colorizer calls, previous uses
Rust palette lookup and current adds fused scaling. Compare within rows.

| Input | Clock | Stock | Repeat | Previous | Current |
|---|---|---:|---:|---:|---:|
| 2 tiles | Complete job | 1.296239 | 1.309217 | 0.431529 | 0.458160 |
| 2 tiles | First coadd | 0.640631 | 0.655850 | 0.332051 | 0.332028 |
| 2 tiles | Final coadd | 0.609495 | 0.608137 | 0.032686 | 0.032765 |
| 2 tiles | Colorizer.to_rgba | 0.006223 | 0.006271 | 0.032833 | 0.004801 |
| 4 tiles | Complete job | 3.342490 | 3.344763 | 1.042460 | 1.075516 |
| 4 tiles | First coadd | 1.651946 | 1.653644 | 0.837437 | 0.838130 |
| 4 tiles | Final coadd | 1.596342 | 1.596678 | 0.086802 | 0.086677 |
| 4 tiles | Colorizer.to_rgba | 0.016199 | 0.016130 | 0.046837 | 0.011553 |
| 8 tiles · guide | Complete job | 13.747216 | 13.746002 | 5.760827 | 5.441428 |
| 8 tiles · guide | First coadd | 3.329924 | 3.328678 | 1.695693 | 1.696602 |
| 8 tiles · guide | Final coadd | 3.303683 | 3.296796 | 0.209706 | 0.208357 |
| 8 tiles · guide | Save three plots | 2.999632 | 3.020227 | 2.890452 | 2.565769 |
| 8 tiles · guide | Colorizer.to_rgba | 0.044979 | 0.047981 | 0.063115 | 0.023446 |

## Paired speedups with 95% bootstrap intervals

Ratios are medians of paired times. Each decision compares current
with the indicated baseline. An unstable stock repeat withholds both
claims. Raw ratios remain visible for diagnosis.

| Input | Clock | Stock / repeat | Stock / current | Previous / current | vs stock | vs previous |
|---|---|---|---|---|---|---|
| 2 tiles | Complete job | 0.989× [0.985, 0.993] | 2.829× [2.822, 2.836] | 0.945× [0.941, 0.948] | Faster | Slower |
| 2 tiles | First coadd | 0.976× [0.968, 0.981] | 1.930× [1.925, 1.933] | 1.002× [0.997, 1.012] | Faster | Inconclusive |
| 2 tiles | Final coadd | 1.002× [0.998, 1.004] | 18.567× [18.283, 18.820] | 0.996× [0.986, 1.007] | Faster | Inconclusive |
| 2 tiles | Colorizer.to_rgba | 0.988× [0.973, 1.055] | 1.298× [1.268, 1.369] | 6.847× [6.784, 6.979] | Unstable repeat | Unstable repeat |
| 4 tiles | Complete job | 0.998× [0.996, 1.002] | 3.106× [3.097, 3.113] | 0.970× [0.965, 0.973] | Faster | Inconclusive |
| 4 tiles | First coadd | 0.997× [0.995, 1.001] | 1.971× [1.959, 1.978] | 0.999× [0.994, 1.005] | Faster | Inconclusive |
| 4 tiles | Final coadd | 0.999× [0.996, 1.002] | 18.422× [17.832, 18.524] | 1.002× [0.983, 1.015] | Faster | Inconclusive |
| 4 tiles | Colorizer.to_rgba | 1.021× [0.972, 1.032] | 1.399× [1.370, 1.410] | 4.055× [4.028, 4.089] | Faster | Faster |
| 8 tiles · guide | Complete job | 1.001× [0.994, 1.005] | 2.530× [2.489, 2.539] | 1.058× [1.047, 1.083] | Faster | Faster |
| 8 tiles · guide | First coadd | 1.001× [0.991, 1.006] | 1.963× [1.933, 1.973] | 0.996× [0.991, 1.006] | Faster | Inconclusive |
| 8 tiles · guide | Final coadd | 1.001× [0.998, 1.003] | 15.943× [15.455, 16.184] | 1.008× [0.958, 1.062] | Faster | Inconclusive |
| 8 tiles · guide | Save three plots | 0.998× [0.976, 1.007] | 1.174× [1.150, 1.188] | 1.132× [1.114, 1.156] | Faster | Faster |
| 8 tiles · guide | Colorizer.to_rgba | 0.929× [0.841, 1.003] | 1.853× [1.761, 2.078] | 2.705× [2.628, 2.827] | Unstable repeat | Unstable repeat |

## Sensitivity to all 16,777,216 ordered resamples

Quantiles of the exact resampling distribution are a sensitivity
check. The 10,000-draw decisions above govern all charts.

| Input | Clock | Stock / repeat | Stock / current | Previous / current | vs stock | vs previous |
|---|---|---|---|---|---|---|
| 2 tiles | Complete job | 0.989× [0.985, 0.993] | 2.829× [2.822, 2.836] | 0.945× [0.941, 0.948] | Faster | Slower |
| 2 tiles | First coadd | 0.976× [0.968, 0.981] | 1.930× [1.925, 1.933] | 1.002× [0.996, 1.012] | Faster | Inconclusive |
| 2 tiles | Final coadd | 1.002× [0.997, 1.004] | 18.567× [18.283, 18.820] | 0.996× [0.986, 1.007] | Faster | Inconclusive |
| 2 tiles | Colorizer.to_rgba | 0.988× [0.973, 1.055] | 1.298× [1.268, 1.369] | 6.847× [6.784, 6.979] | Unstable repeat | Unstable repeat |
| 4 tiles | Complete job | 0.998× [0.996, 1.002] | 3.106× [3.097, 3.113] | 0.970× [0.965, 0.973] | Faster | Inconclusive |
| 4 tiles | First coadd | 0.997× [0.995, 1.001] | 1.971× [1.959, 1.978] | 0.999× [0.994, 1.005] | Faster | Inconclusive |
| 4 tiles | Final coadd | 0.999× [0.996, 1.002] | 18.422× [17.832, 18.524] | 1.002× [0.983, 1.015] | Faster | Inconclusive |
| 4 tiles | Colorizer.to_rgba | 1.021× [0.972, 1.032] | 1.399× [1.370, 1.410] | 4.055× [4.028, 4.089] | Faster | Faster |
| 8 tiles · guide | Complete job | 1.001× [0.994, 1.005] | 2.530× [2.489, 2.539] | 1.058× [1.047, 1.083] | Faster | Faster |
| 8 tiles · guide | First coadd | 1.001× [0.990, 1.006] | 1.963× [1.933, 1.973] | 0.996× [0.991, 1.006] | Faster | Inconclusive |
| 8 tiles · guide | Final coadd | 1.001× [0.998, 1.003] | 15.943× [15.455, 16.184] | 1.008× [0.958, 1.062] | Faster | Inconclusive |
| 8 tiles · guide | Save three plots | 0.998× [0.976, 1.007] | 1.174× [1.150, 1.188] | 1.132× [1.114, 1.156] | Faster | Faster |
| 8 tiles · guide | Colorizer.to_rgba | 0.929× [0.841, 1.003] | 1.853× [1.761, 2.078] | 2.705× [2.628, 2.827] | Unstable repeat | Unstable repeat |

## CPU and memory

Each entry shows median job CPU seconds and two maximum RSS readings
in MiB. The first peak includes setup and verification. The second
includes the extra color calculation. Both cover the scored visits.

| Data | CPU | Stock | Repeat | Previous | Current |
|---|---|---|---|---|---|
| [2 tiles](medium.json) | AMD EPYC 9V74 80-Core Processor | 1.296 / 281.6 / 281.6 | 1.309 / 281.6 / 281.6 | 0.431 / 253.8 / 253.8 | 0.458 / 254.5 / 254.5 |
| [4 tiles](large.json) | AMD EPYC 7763 64-Core Processor | 3.341 / 332.7 / 332.7 | 3.343 / 332.7 / 332.7 | 1.042 / 340.5 / 340.5 | 1.075 / 341.1 / 341.1 |
| [8 tiles · guide](super.json) | AMD EPYC 7763 64-Core Processor | 13.737 / 630.3 / 630.3 | 13.728 / 633.6 / 633.6 | 5.758 / 765.0 / 765.0 | 5.439 / 704.6 / 704.6 |

## Preloaded Colorizer calls

[Matched protocol](WARM.md) ·
[Source](https://github.com/BowangLan/rastropy/tree/ccb1de5970d155c93199ff2fd2ac62624b73bb71) ·
[Hosted jobs](https://github.com/BowangLan/rastropy/actions/runs/50410652504)

The separate calls above use unequal import states. In particular the
previous configuration loads the rendering module for the first time.
Use the matched measurements below for the cost of repeated display.
One round contains four calls per arm, with scope setup and exit per
call. Each entry gives median wall and CPU milliseconds per call
over 24 paired rounds and the worker peak in MiB. The peak can include
the parent process memory at launch. It does not isolate allocations
made by the color call.

| Data | CPU | Stock | Repeat | Previous | Current |
|---|---|---|---|---|---|
| [medium](warm-medium.json) | AMD EPYC 7763 64-Core Processor | 5.651 / 5.651 / 274.4 | 5.597 / 5.594 / 274.4 | 5.966 / 5.961 / 274.4 | 5.472 / 5.471 / 274.4 |
| [large](warm-large.json) | INTEL(R) XEON(R) PLATINUM 8573C | 33.204 / 33.196 / 335.8 | 33.154 / 33.139 / 335.8 | 20.880 / 20.852 / 335.8 | 18.156 / 18.145 / 335.8 |
| [super](warm-super.json) | AMD EPYC 9V45 96-Core Processor | 30.361 / 30.351 / 630.7 | 31.055 / 31.050 / 630.7 | 16.980 / 16.977 / 630.7 | 15.273 / 15.269 / 630.7 |

| Data | Stock / repeat | Stock / current | Previous / current | vs stock | vs previous |
|---|---|---|---|---|---|
| medium | 1.010× [0.993, 1.020] | 1.038× [1.023, 1.047] | 1.094× [1.086, 1.097] | Inconclusive | Faster |
| large | 0.992× [0.985, 1.021] | 1.819× [1.799, 1.904] | 1.171× [1.128, 1.188] | Faster | Faster |
| super | 0.980× [0.974, 0.986] | 1.989× [1.977, 1.996] | 1.114× [1.109, 1.118] | Faster | Faster |
