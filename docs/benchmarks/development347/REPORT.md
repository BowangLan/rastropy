# Collecting SDSS photometry from packed FITS tables

[Measured revision](https://github.com/BowangLan/rastropy/tree/9e308a7270daaaf2482043f5ef4fb1de6d9f91e8) ·
[Four hosts](https://github.com/BowangLan/rastropy/actions/runs/50367965133) ·
[Protocol](METHOD.md) · [Correctness and limitations](PROOF.md)

Each catalog has 32 timed rounds. Stock and Repeat use unmodified
Astropy. Columns and Rastropy use the same Rust lookup, index relabeling
and FITS writer. Columns gathers each column with Astropy. Rastropy
copies packed rows and separates their fields in Rust.

Times are medians in milliseconds. Speedups are medians of paired
ratios. The intervals resample whole rounds within fixed hosts. Selection
contains lookup and gathering. The full FITS time includes reading, indexing,
selection and output. The controls compare two Astropy visits. A control
interval outside 0.95–1.05 withholds both speedups for that row.

## Elapsed time

| Rows | Task | Stock | Repeat | Columns | Rastropy | Stock / Repeat |
|---:|---|---:|---:|---:|---:|---|
| 10,000 | Read FITS | 3.133 | 3.110 | 3.135 | 3.143 | 0.999× [0.990, 1.016] |
| 10,000 | Build index | 0.296 | 0.295 | 0.292 | 0.301 | 1.004× [0.994, 1.009] |
| 10,000 | Look up names | 231.017 | 231.099 | 0.658 | 0.651 | 1.003× [0.999, 1.005] |
| 10,000 | Gather rows | 10.326 | 10.353 | 1.144 | 1.002 | 0.997× [0.993, 1.005] |
| 10,000 | Select by name | 241.322 | 241.593 | 1.813 | 1.662 | 1.002× [0.999, 1.005] |
| 10,000 | Write FITS | 4.986 | 4.986 | 3.153 | 3.149 | 0.999× [0.989, 1.006] |
| 10,000 | FITS to FITS | 249.763 | 249.982 | 8.412 | 8.278 | 1.002× [0.999, 1.005] |
| 105,783 | Read FITS | 4.805 | 4.820 | 4.784 | 4.831 | 1.001× [0.990, 1.014] |
| 105,783 | Build index | 1.850 | 1.858 | 1.842 | 1.836 | 1.000× [0.992, 1.016] |
| 105,783 | Look up names | 2417.235 | 2420.524 | 7.437 | 7.450 | 1.000× [0.996, 1.001] |
| 105,783 | Gather rows | 117.330 | 116.979 | 8.524 | 5.646 | 1.000× [0.988, 1.017] |
| 105,783 | Select by name | 2540.492 | 2539.543 | 15.931 | 13.103 | 0.999× [0.996, 1.001] |
| 105,783 | Write FITS | 16.047 | 16.002 | 7.863 | 7.978 | 0.997× [0.990, 1.012] |
| 105,783 | FITS to FITS | 2563.186 | 2562.198 | 30.446 | 27.841 | 0.999× [0.996, 1.001] |
| 528,915 | Read FITS | 14.507 | 14.543 | 14.586 | 14.502 | 1.000× [0.992, 1.011] |
| 528,915 | Build index | 9.843 | 9.859 | 9.864 | 9.889 | 1.001× [0.998, 1.008] |
| 528,915 | Look up names | 2521.879 | 2523.121 | 21.233 | 21.260 | 0.998× [0.996, 1.001] |
| 528,915 | Gather rows | 649.269 | 652.288 | 97.333 | 37.255 | 1.000× [0.984, 1.012] |
| 528,915 | Select by name | 3174.980 | 3179.208 | 118.133 | 58.469 | 1.000× [0.993, 1.004] |
| 528,915 | Write FITS | 87.828 | 87.914 | 49.329 | 49.479 | 1.004× [0.998, 1.009] |
| 528,915 | FITS to FITS | 3287.669 | 3290.937 | 190.241 | 132.902 | 1.000× [0.995, 1.004] |

| Rows | Task | Astropy / Rastropy | Columns / Rastropy | Decisions |
|---:|---|---|---|---|
| 10,000 | Read FITS | 1.001× [0.989, 1.005] | 0.998× [0.989, 1.010] | Inconclusive / Inconclusive |
| 10,000 | Build index | 0.999× [0.982, 1.007] | 0.995× [0.968, 1.004] | Inconclusive / Inconclusive |
| 10,000 | Look up names | 342.339× [340.440, 346.866] | 1.002× [0.989, 1.013] | Faster / Inconclusive |
| 10,000 | Gather rows | 10.177× [10.094, 10.291] | 1.144× [1.136, 1.157] | Faster / Faster |
| 10,000 | Select by name | 141.347× [140.505, 143.877] | 1.089× [1.080, 1.101] | Faster / Faster |
| 10,000 | Write FITS | 1.569× [1.556, 1.580] | 1.004× [1.002, 1.011] | Faster / Inconclusive |
| 10,000 | FITS to FITS | 29.525× [29.163, 29.733] | 1.020× [1.016, 1.026] | Faster / Inconclusive |
| 105,783 | Read FITS | 1.002× [0.989, 1.012] | 0.997× [0.989, 1.004] | Inconclusive / Inconclusive |
| 105,783 | Build index | 1.006× [0.998, 1.015] | 1.004× [0.999, 1.012] | Inconclusive / Inconclusive |
| 105,783 | Look up names | 320.403× [316.153, 323.478] | 1.000× [0.990, 1.006] | Faster / Inconclusive |
| 105,783 | Gather rows | 20.236× [19.442, 20.709] | 1.565× [1.503, 1.610] | Faster / Faster |
| 105,783 | Select by name | 186.478× [182.415, 190.592] | 1.255× [1.212, 1.280] | Faster / Faster |
| 105,783 | Write FITS | 1.970× [1.947, 2.001] | 1.011× [1.005, 1.018] | Faster / Inconclusive |
| 105,783 | FITS to FITS | 89.264× [87.075, 91.005] | 1.114× [1.104, 1.127] | Faster / Faster |
| 528,915 | Read FITS | 1.000× [0.993, 1.006] | 1.001× [0.988, 1.007] | Inconclusive / Inconclusive |
| 528,915 | Build index | 0.994× [0.991, 1.002] | 1.000× [0.996, 1.006] | Inconclusive / Inconclusive |
| 528,915 | Look up names | 108.716× [106.403, 116.917] | 0.998× [0.993, 1.013] | Faster / Inconclusive |
| 528,915 | Gather rows | 17.744× [17.497, 17.996] | 2.612× [2.567, 2.663] | Faster / Faster |
| 528,915 | Select by name | 52.447× [51.841, 53.509] | 2.013× [1.967, 2.042] | Faster / Faster |
| 528,915 | Write FITS | 1.768× [1.742, 1.805] | 1.004× [0.989, 1.015] | Faster / Inconclusive |
| 528,915 | FITS to FITS | 24.205× [24.041, 24.599] | 1.455× [1.428, 1.473] | Faster / Faster |

## Process CPU time

| Rows | Task | Stock | Repeat | Columns | Rastropy | Stock / Repeat |
|---:|---|---:|---:|---:|---:|---|
| 10,000 | Read FITS | 3.133 | 3.110 | 3.134 | 3.142 | 0.999× [0.990, 1.016] |
| 10,000 | Build index | 0.297 | 0.295 | 0.293 | 0.302 | 1.004× [0.994, 1.010] |
| 10,000 | Look up names | 230.988 | 231.062 | 0.659 | 0.652 | 1.003× [0.998, 1.005] |
| 10,000 | Gather rows | 10.317 | 10.354 | 1.144 | 1.002 | 0.997× [0.993, 1.005] |
| 10,000 | Select by name | 241.304 | 241.394 | 1.813 | 1.662 | 1.002× [0.999, 1.006] |
| 10,000 | Write FITS | 4.987 | 4.986 | 3.154 | 3.150 | 0.999× [0.989, 1.006] |
| 10,000 | FITS to FITS | 249.738 | 249.793 | 8.411 | 8.277 | 1.002× [0.999, 1.005] |
| 105,783 | Read FITS | 4.803 | 4.818 | 4.783 | 4.830 | 1.001× [0.990, 1.014] |
| 105,783 | Build index | 1.851 | 1.858 | 1.843 | 1.836 | 1.000× [0.992, 1.016] |
| 105,783 | Look up names | 2417.103 | 2420.389 | 7.438 | 7.451 | 1.000× [0.996, 1.001] |
| 105,783 | Gather rows | 117.329 | 116.978 | 8.526 | 5.648 | 1.000× [0.988, 1.017] |
| 105,783 | Select by name | 2540.348 | 2539.407 | 15.931 | 13.103 | 0.999× [0.996, 1.001] |
| 105,783 | Write FITS | 16.049 | 16.005 | 7.865 | 7.980 | 0.997× [0.990, 1.011] |
| 105,783 | FITS to FITS | 2563.041 | 2562.059 | 30.444 | 27.834 | 0.999× [0.996, 1.001] |
| 528,915 | Read FITS | 14.507 | 14.531 | 14.587 | 14.502 | 1.000× [0.992, 1.011] |
| 528,915 | Build index | 9.844 | 9.861 | 9.866 | 9.892 | 1.000× [0.998, 1.008] |
| 528,915 | Look up names | 2521.395 | 2522.907 | 21.236 | 21.263 | 0.999× [0.996, 1.001] |
| 528,915 | Gather rows | 649.217 | 652.125 | 97.328 | 37.258 | 1.000× [0.983, 1.014] |
| 528,915 | Select by name | 3174.668 | 3177.147 | 117.887 | 58.469 | 1.000× [0.993, 1.004] |
| 528,915 | Write FITS | 87.826 | 87.912 | 49.248 | 49.470 | 1.004× [0.998, 1.009] |
| 528,915 | FITS to FITS | 3287.356 | 3288.456 | 190.216 | 132.875 | 1.000× [0.995, 1.004] |

| Rows | Task | Astropy / Rastropy | Columns / Rastropy | Decisions |
|---:|---|---|---|---|
| 10,000 | Read FITS | 1.000× [0.989, 1.005] | 0.998× [0.989, 1.010] | Inconclusive / Inconclusive |
| 10,000 | Build index | 0.999× [0.982, 1.007] | 0.995× [0.968, 1.004] | Inconclusive / Inconclusive |
| 10,000 | Look up names | 342.168× [340.246, 346.645] | 1.002× [0.989, 1.013] | Faster / Inconclusive |
| 10,000 | Gather rows | 10.171× [10.089, 10.285] | 1.144× [1.136, 1.157] | Faster / Faster |
| 10,000 | Select by name | 141.329× [140.492, 143.865] | 1.089× [1.080, 1.101] | Faster / Faster |
| 10,000 | Write FITS | 1.569× [1.556, 1.580] | 1.004× [1.002, 1.011] | Faster / Inconclusive |
| 10,000 | FITS to FITS | 29.526× [29.168, 29.735] | 1.020× [1.016, 1.025] | Faster / Inconclusive |
| 105,783 | Read FITS | 1.002× [0.989, 1.013] | 0.997× [0.988, 1.004] | Inconclusive / Inconclusive |
| 105,783 | Build index | 1.006× [0.998, 1.012] | 1.004× [0.999, 1.012] | Inconclusive / Inconclusive |
| 105,783 | Look up names | 320.355× [316.045, 323.422] | 1.000× [0.990, 1.004] | Faster / Inconclusive |
| 105,783 | Gather rows | 20.229× [19.546, 20.697] | 1.565× [1.503, 1.610] | Faster / Faster |
| 105,783 | Select by name | 186.462× [182.703, 190.577] | 1.255× [1.212, 1.280] | Faster / Faster |
| 105,783 | Write FITS | 1.970× [1.947, 2.000] | 1.011× [1.005, 1.018] | Faster / Inconclusive |
| 105,783 | FITS to FITS | 89.276× [87.300, 91.018] | 1.114× [1.104, 1.127] | Faster / Faster |
| 528,915 | Read FITS | 1.000× [0.994, 1.006] | 1.001× [0.989, 1.007] | Inconclusive / Inconclusive |
| 528,915 | Build index | 0.994× [0.991, 1.002] | 1.000× [0.996, 1.006] | Inconclusive / Inconclusive |
| 528,915 | Look up names | 108.685× [106.410, 116.952] | 0.998× [0.993, 1.014] | Faster / Inconclusive |
| 528,915 | Gather rows | 17.740× [17.487, 17.984] | 2.612× [2.567, 2.663] | Faster / Faster |
| 528,915 | Select by name | 52.443× [51.834, 53.505] | 2.013× [1.967, 2.042] | Faster / Faster |
| 528,915 | Write FITS | 1.768× [1.742, 1.805] | 1.000× [0.988, 1.013] | Faster / Inconclusive |
| 528,915 | FITS to FITS | 24.203× [24.039, 24.600] | 1.450× [1.428, 1.472] | Faster / Faster |

## Individual hosts

Median elapsed milliseconds in the order Stock, Repeat, Columns and
Rastropy. Peak RSS in MiB includes every method
and validation in that process.

| Host | Rows | Gather rows | FITS to FITS | Peak MiB |
|---|---:|---|---|---:|
| [0](host0.json) AMD EPYC 9V45 96-Core Processor | 10,000 | 7.324 / 7.372 / 0.883 / 0.784 | 180.242 / 177.934 / 6.766 / 6.641 | 93.6 |
| [0](host0.json) AMD EPYC 9V45 96-Core Processor | 105,783 | 82.003 / 79.933 / 8.080 / 4.719 | 1828.558 / 1831.983 / 27.036 / 22.836 | 136.7 |
| [0](host0.json) AMD EPYC 9V45 96-Core Processor | 528,915 | 546.125 / 560.584 / 99.276 / 30.782 | 2393.611 / 2412.487 / 184.176 / 113.310 | 339.0 |
| [1](host1.json) AMD EPYC 9V74 80-Core Processor | 10,000 | 10.312 / 10.353 / 1.145 / 1.001 | 248.759 / 250.337 / 8.551 / 8.288 | 93.6 |
| [1](host1.json) AMD EPYC 9V74 80-Core Processor | 105,783 | 118.001 / 120.163 / 8.563 / 5.823 | 2558.717 / 2556.965 / 30.780 / 28.130 | 137.6 |
| [1](host1.json) AMD EPYC 9V74 80-Core Processor | 528,915 | 666.340 / 658.915 / 96.381 / 36.893 | 3300.454 / 3300.563 / 192.131 / 132.945 | 339.1 |
| [2](host2.json) AMD EPYC 9V74 80-Core Processor | 10,000 | 10.373 / 10.362 / 1.142 / 1.003 | 250.138 / 249.747 / 8.385 / 8.235 | 93.4 |
| [2](host2.json) AMD EPYC 9V74 80-Core Processor | 105,783 | 116.472 / 116.552 / 8.465 / 5.465 | 2564.549 / 2566.877 / 30.339 / 27.304 | 137.6 |
| [2](host2.json) AMD EPYC 9V74 80-Core Processor | 528,915 | 640.541 / 640.646 / 92.435 / 37.510 | 3261.703 / 3265.786 / 188.591 / 132.881 | 338.7 |
| [3](host3.json) AMD EPYC 9V74 80-Core Processor | 10,000 | 10.532 / 10.456 / 1.218 / 1.057 | 254.939 / 253.595 / 9.015 / 8.855 | 93.5 |
| [3](host3.json) AMD EPYC 9V74 80-Core Processor | 105,783 | 134.200 / 129.160 / 11.893 / 6.649 | 2583.395 / 2596.149 / 35.056 / 29.747 | 138.0 |
| [3](host3.json) AMD EPYC 9V74 80-Core Processor | 528,915 | 737.508 / 720.051 / 105.793 / 39.090 | 3390.505 / 3387.155 / 206.279 / 142.624 | 339.0 |
