# Fermi LAT binary tables

Revision `f6fe18989bb9341e03ca7360e36fb4ee7ca2fa00` and previous `0285519b5946b81b3dd98f902dba5591952b77d8`.
These are in-process medians in milliseconds, including local file I/O.
Ratios are medians of paired wall times with 95% bootstrap intervals.
Compare within a row. Each tier uses one logical CPU. The two stock
processes run without Rastropy. A control interval outside the required
range invalidates both speed verdicts.

## Table.read

| Size | Rounds | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| medium | 16 | 31.581 | 31.760 | 31.551 | 19.321 | 1.629× [1.619, 1.644] | 1.633× [1.617, 1.649] | 0.991× [0.985, 1.001] | Faster | Faster |
| large | 12 | 292.603 | 292.442 | 292.318 | 26.727 | 10.973× [10.900, 10.992] | 10.953× [10.896, 11.025] | 0.998× [0.985, 1.009] | Faster | Faster |
| super | 8 | 858.516 | 857.740 | 856.604 | 69.147 | 12.476× [12.415, 12.663] | 12.420× [12.223, 12.475] | 1.000× [0.946, 1.034] | Unstable control | Unstable control |

## FITS selection and export

| Size | Rounds | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| medium | 16 | 50.974 | 50.870 | 50.939 | 25.380 | 2.016× [2.000, 2.028] | 2.015× [2.005, 2.019] | 1.003× [0.995, 1.013] | Faster | Faster |
| large | 12 | 530.677 | 537.267 | 540.241 | 119.028 | 4.433× [4.380, 4.513] | 4.517× [4.469, 4.586] | 0.991× [0.981, 1.000] | Faster | Faster |
| super | 8 | 1,850.565 | 1,849.112 | 1,849.089 | 349.259 | 5.290× [5.268, 5.352] | 5.302× [5.268, 5.533] | 0.999× [0.992, 1.012] | Faster | Faster |

The next two sets of rows split the export operation at the call
to the writer. They share the same trials. Ratios need not add, and
each stage must pass its own stock control.

## Selection only

| Size | Rounds | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| medium | 16 | 29.316 | 29.429 | 29.458 | 17.681 | 1.659× [1.648, 1.690] | 1.670× [1.661, 1.681] | 1.000× [0.987, 1.012] | Faster | Faster |
| large | 12 | 349.708 | 351.032 | 352.187 | 86.079 | 4.052× [3.983, 4.093] | 4.085× [4.006, 4.108] | 0.998× [0.987, 1.001] | Faster | Faster |
| super | 8 | 1,044.453 | 1,043.394 | 1,044.686 | 257.732 | 4.050× [4.035, 4.133] | 4.061× [4.039, 4.089] | 1.000× [0.998, 1.019] | Faster | Faster |

## Write only

| Size | Rounds | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| medium | 16 | 21.586 | 21.473 | 21.482 | 7.662 | 2.820× [2.781, 2.843] | 2.795× [2.786, 2.826] | 1.008× [1.002, 1.015] | Faster | Faster |
| large | 12 | 181.417 | 184.438 | 187.948 | 32.799 | 5.568× [5.390, 5.623] | 5.750× [5.567, 5.827] | 0.978× [0.970, 0.998] | Faster | Faster |
| super | 8 | 802.872 | 804.173 | 803.678 | 91.626 | 8.769× [8.714, 8.784] | 8.761× [8.710, 8.791] | 0.998× [0.994, 1.002] | Faster | Faster |

## Cumulative worker peak memory

MiB including setup and validation. Sizes are overlapping prefixes.
Full reads include all 23 columns. The input and selected row counts
refer to the export operation.

| Size | Input | Selected | CPU | Stock | Control | Previous | Current |
|---|---:|---:|---|---:|---:|---:|---:|
| medium | 100,000 | 43,950 | AMD EPYC 7763 64-Core Processor | 90.2 | 90.2 | 91.4 | 91.2 |
| large | 1,000,000 | 518,747 | AMD EPYC 9V74 80-Core Processor | 271.5 | 271.3 | 273.5 | 273.7 |
| super | 3,776,789 | 1,902,893 | AMD EPYC 9V45 96-Core Processor | 826.5 | 826.2 | 828.4 | 828.6 |
