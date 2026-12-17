# Pixel-integrated Gaussian images and spectra

The [method](METHOD.md) uses 12 balanced rounds after a validation round
for each job. All times are medians in milliseconds. Each ratio is the
median of within-round wall time ratios. Brackets contain the 95%
paired bootstrap interval. The clocks include FITS reading, scope
entry, all calculations and scope exit in a warm interpreter.

## End-to-end comparisons

| Task | Stock | Repeat stock | Scoped | Stock / scoped | Stock / repeat | Decision |
|---|---:|---:|---:|---:|---:|---|
| [M67 · 4 stars](medium.json) | 4456.707 | 4460.321 | 9.462 | 470.924× [459.699, 480.512] | 0.998× [0.997, 1.002] | At least 100× |
| [M67 · 16 stars](large.json) | 14355.050 | 14363.791 | 10.811 | 1318.859× [1289.717, 1345.180] | 1.003× [0.994, 1.007] | At least 100× |
| [M67 · 64 stars](super.json) | 120560.214 | 120878.006 | 52.008 | 2321.651× [2304.648, 2343.549] | 0.998× [0.995, 1.000] | At least 100× |
| [M67 · image smoothing](field.json) | 1228.694 | 1225.525 | 52.763 | 23.292× [21.952, 23.387] | 1.001× [0.999, 1.003] | Gain |
| [SDSS · spectrum smoothing](spectrum.json) | 11.098 | 11.111 | 3.806 | 2.904× [2.880, 2.944] | 1.002× [0.988, 1.012] | Gain |

All three stellar tests use the same observed plate with nested
catalogs. They measure injection and exact aperture sums at known
positions. Smoothing includes construction and convolution. These
experiments leave the selected Photutils and Specutils guides and the
[ten-project assessment](../../workflow-notes/project-results.json) unchanged.

## Alternative algorithms

The integrated scope, ordinary center sampling and ordinary factor-ten
oversampling generate different images. Changed counts, maximum absolute
differences and mean absolute differences compare each alternative with
stock integration. Use the before-to-after aperture increment for each
artificial star or all output pixels for smoothing. Differences are in
the native numerical units of each input. Each alternative is timed
after the main triple. The two alternatives exchange order across rounds.

| Task | Integrated ms | Alternative | Time ms | Changed / total | Max | Mean |
|---|---:|---|---:|---:|---:|---:|
| M67 · 4 stars | 9.462 | center | 7.937 | 4 / 4 | 18.08012 | 12.19747 |
| M67 · 4 stars | 9.462 | oversample | 8.397 | 4 / 4 | 0.198619 | 0.1336647 |
| M67 · 16 stars | 10.811 | center | 7.826 | 16 / 16 | 28.53139 | 11.5466 |
| M67 · 16 stars | 10.811 | oversample | 8.769 | 16 / 16 | 0.307087 | 0.1284998 |
| M67 · 64 stars | 52.008 | center | 20.684 | 64 / 64 | 30.54162 | 11.93767 |
| M67 · 64 stars | 52.008 | oversample | 31.303 | 64 / 64 | 0.3296466 | 0.1328367 |
| M67 · image smoothing | 52.763 | center | 52.794 | 1,121,481 / 1,121,481 | 173.7226 | 4.85172 |
| M67 · image smoothing | 52.763 | oversample | 52.344 | 1,121,481 / 1,121,481 | 1.676712 | 0.04672122 |
| SDSS · spectrum smoothing | 3.806 | center | 3.652 | 3,827 / 3,827 | 2.854205 | 0.03418373 |
| SDSS · spectrum smoothing | 3.806 | oversample | 3.685 | 3,827 / 3,827 | 0.02807535 | 0.0003375558 |

## Resources

All runs used one logical CPU. Peak RSS covers the whole job including
all algorithms and observation checks. CPU medians cover the timed calls.

| Task | Processor | Peak MiB | Stock CPU ms | Scoped CPU ms |
|---|---|---:|---:|---:|
| M67 · 4 stars | Intel(R) Xeon(R) 6975P-C | 194.4 | 4456.411 | 9.462 |
| M67 · 16 stars | AMD EPYC 9V45 96-Core Processor | 192.6 | 14351.457 | 10.817 |
| M67 · 64 stars | AMD EPYC 7763 64-Core Processor | 194.5 | 120536.688 | 52.013 |
| M67 · image smoothing | AMD EPYC 9V74 80-Core Processor | 203.3 | 1228.634 | 52.754 |
| SDSS · spectrum smoothing | INTEL(R) XEON(R) PLATINUM 8573C | 151.9 | 11.093 | 3.811 |

## Comparisons and limits

All 335 visits matched the selected reference observations within
their own job and algorithm. Dispatch recording was confined to the
35 validation visits. Both extra scoped calls per job verified that
the center and oversample results still use the original algorithms.

The [local probes](local.json) ran before the timed jobs. Stock and
scoped integration matched on four stars and both smoothing cases.
The larger probes used only the scoped path for integration. The
following fields differ between these probes and the hosted stock
references for each corresponding method. A table field contains
the measured columns. Hashes cannot quantify a numerical difference.

| Task | Integrated | Center | Oversampled |
|---|---|---|---|
| M67 · 4 stars | injected, sources | sources | sources |
| M67 · 16 stars | injected, sources | sources | injected, sources |
| M67 · 64 stars | None | None | None |
| M67 · image smoothing | kernel, result | None | kernel, result |
| SDSS · spectrum smoothing | kernel, result | kernel, result | None |

The [single-host comparison](CPU.md) measures the effect of changing
NumPy CPU dispatch on the same workload. Bitwise agreement across
machines remains open. See the
[proof obligations](PROOF.md), [reproduction commands](README.md),
[measured commit](https://github.com/BowangLan/rastropy/tree/f42246ce92dd1873172905b1632974b60ce36c66),
[public jobs](https://github.com/BowangLan/rastropy/actions/runs/50056977504)
and [archive checksums](pins.json).
