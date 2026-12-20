# Importing SDSS catalogs with Astropy and Rastropy

[Charts](README.md) · [Protocol and input files](METHOD.md) · [Parity checks](PROOF.md)
· [Measured revision](https://github.com/BowangLan/rastropy/tree/861d69a89ccabfc5b131ae6164439a799e32fa96) · [Run](https://github.com/BowangLan/rastropy/actions/runs/50603621224)

**Start with the file rows.** Importing a Table includes reading the
extension and copying every field, with ASCII strings decoded. Retaining
FITS columns includes opening the file and closing it while the column
definitions remain in use. Each method clock sits inside the preceding
file clock. They overlap. The two imports produce different objects.

All 336 timed visits and 16 warm-ups matched the independent
[raw field and decoded table digests](reference.jsonl). Four processes
used logical CPU 0 on Intel(R) Xeon(R) 6975P-C, Linux x86-64,
Python 3.12.16, Astropy 7.2.4 and NumPy 2.5.5. Timing starts
after the input files have been read at least once.

Times are medians in milliseconds. Speedup is the median of within-round
ratios with a 95% paired bootstrap interval. Dividing the displayed
medians may give a different number. Withhold a verdict if the Astropy
repeat interval leaves 0.95–1.05. For the two FITS column clocks also
require both native runs to agree to this tolerance. A gain needs a
median above 1.05 and lower endpoint above 1. A 100× claim needs a
lower endpoint of at least 100.

The **Copies** worker accelerates field copies for Table. **Rastropy**
also accelerates string decoding for Table. Both workers use the same
Rust path for retaining FITS columns. The additional comparisons
isolate the effect of adding the text decoder to the copy scope on
this input. They include the cost of scope entry on the file clock.

## DR12 prefix · 16,384 rows

23 fields · 1 ASCII · 212 bytes per row · [32 rounds](standard.json)

| Elapsed ms | Astropy | Repeat | Copies | Rastropy | Speedup | Result |
|---|---:|---:|---:|---:|---|---|
| File → Table | 10.147 | 10.175 | 9.684 | 6.120 | 1.649× [1.635, 1.693] | Faster |
| Table(rows) | 5.716 | 5.743 | 5.256 | 1.640 | 3.438× [3.391, 3.579] | Faster |
| File → FITS columns | 5.496 | 5.467 | 4.854 | 4.858 | 1.129× [1.123, 1.135] | Faster |
| hdus.close() | 1.313 | 1.310 | 0.639 | 0.633 | 2.080× [2.021, 2.108] | Faster |

| Repeat checks | Astropy / repeat | Copies / Rastropy for FITS columns |
|---|---:|---:|
| File → Table | 0.993× [0.982785, 1.018640] | Different paths |
| Table(rows) | 0.984× [0.976712, 1.012452] | Different paths |
| File → FITS columns | 1.003× [0.999872, 1.008997] | 0.995× [0.991479, 1.000347] |
| hdus.close() | 0.999× [0.995247, 1.013625] | 1.015× [0.989376, 1.027231] |

| Table steps | Astropy / Copies | Copies / Rastropy |
|---|---|---|
| File → Table | 1.039× [1.029, 1.048] · Inconclusive | 1.578× [1.567, 1.593] · Faster |
| Table(rows) | 1.082× [1.065, 1.088] · Faster | 3.195× [3.112, 3.252] · Faster |

| CPU ms | Astropy | Repeat | Copies | Rastropy | Astropy / Rastropy |
|---|---:|---:|---:|---:|---|
| File → Table | 10.149 | 10.177 | 9.679 | 6.121 | 1.648× [1.635, 1.694] |
| Table(rows) | 5.719 | 5.747 | 5.259 | 1.644 | 3.434× [3.387, 3.575] |
| File → FITS columns | 5.498 | 5.469 | 4.856 | 4.859 | 1.129× [1.123, 1.136] |
| hdus.close() | 1.315 | 1.312 | 0.642 | 0.636 | 2.076× [2.017, 2.104] |

## DR12 superset · 546,856 rows

23 fields · 1 ASCII · 212 bytes per row · [20 rounds](medium.json)

| Elapsed ms | Astropy | Repeat | Copies | Rastropy | Speedup | Result |
|---|---:|---:|---:|---:|---|---|
| File → Table | 264.359 | 260.584 | 202.480 | 71.331 | 3.694× [3.677, 3.721] | Faster |
| Table(rows) | 259.160 | 255.447 | 197.194 | 66.003 | 3.914× [3.892, 3.940] | Faster |
| File → FITS columns | 112.743 | 107.004 | 47.741 | 48.114 | 2.341× [2.229, 2.396] | Faster |
| hdus.close() | 108.350 | 102.577 | 43.067 | 43.570 | Withheld | Unstable |

| Repeat checks | Astropy / repeat | Copies / Rastropy for FITS columns |
|---|---:|---:|
| File → Table | 1.017× [1.005288, 1.022505] | Different paths |
| Table(rows) | 1.018× [1.005359, 1.022863] | Different paths |
| File → FITS columns | 1.012× [0.987086, 1.047896] | 1.001× [0.988071, 1.004450] |
| hdus.close() | 1.013× [0.986328, 1.050016] | 1.002× [0.987587, 1.004640] |

| Table steps | Astropy / Copies | Copies / Rastropy |
|---|---|---|
| File → Table | 1.308× [1.280, 1.322] · Faster | 2.820× [2.809, 2.839] · Faster |
| Table(rows) | 1.317× [1.288, 1.331] · Faster | 2.966× [2.953, 2.988] · Faster |

| CPU ms | Astropy | Repeat | Copies | Rastropy | Astropy / Rastropy |
|---|---:|---:|---:|---:|---|
| File → Table | 264.326 | 260.582 | 202.201 | 71.321 | 3.693× [3.676, 3.721] |
| Table(rows) | 259.132 | 255.446 | 196.936 | 65.994 | 3.914× [3.891, 3.939] |
| File → FITS columns | 112.744 | 106.996 | 47.743 | 48.116 | 2.341× [2.229, 2.396] |
| hdus.close() | 108.354 | 102.572 | 43.072 | 43.574 | Withheld |

## DR16 main · 750,414 rows

183 fields · 9 ASCII · 2,290 bytes per row · [16 rounds](large.json)

| Elapsed ms | Astropy | Repeat | Copies | Rastropy | Speedup | Result |
|---|---:|---:|---:|---:|---|---|
| File → Table | 3,293.647 | 3,286.387 | 2,827.132 | 1,008.293 | 3.272× [3.222, 3.371] | Faster |
| Table(rows) | 3,265.362 | 3,257.541 | 2,798.190 | 979.117 | 3.340× [3.288, 3.440] | Faster |
| File → FITS columns | 1,561.526 | 1,568.682 | 707.817 | 710.089 | Withheld | Unstable |
| hdus.close() | 1,540.577 | 1,547.676 | 686.602 | 689.037 | Withheld | Unstable |

| Repeat checks | Astropy / repeat | Copies / Rastropy for FITS columns |
|---|---:|---:|
| File → Table | 0.999× [0.988078, 1.019186] | Different paths |
| Table(rows) | 0.999× [0.988012, 1.019436] | Different paths |
| File → FITS columns | 1.007× [0.947641, 1.034739] | 1.006× [0.996535, 1.016770] |
| hdus.close() | 1.007× [0.947087, 1.035423] | 1.007× [0.996740, 1.017728] |

| Table steps | Astropy / Copies | Copies / Rastropy |
|---|---|---|
| File → Table | 1.175× [1.152, 1.210] · Faster | 2.800× [2.769, 2.841] · Faster |
| Table(rows) | 1.177× [1.154, 1.212] · Faster | 2.852× [2.823, 2.897] · Faster |

| CPU ms | Astropy | Repeat | Copies | Rastropy | Astropy / Rastropy |
|---|---:|---:|---:|---:|---|
| File → Table | 3,293.423 | 3,286.089 | 2,826.966 | 1,008.169 | 3.272× [3.222, 3.371] |
| Table(rows) | 3,265.139 | 3,257.320 | 2,798.025 | 979.068 | 3.340× [3.288, 3.440] |
| File → FITS columns | 1,560.815 | 1,568.566 | 707.702 | 710.055 | Withheld |
| hdus.close() | 1,539.869 | 1,547.564 | 686.566 | 689.007 | Withheld |

## DR16 superset · 1,440,615 rows

97 fields · 7 ASCII · 1,723 bytes per row · [16 rounds](super.json)

| Elapsed ms | Astropy | Repeat | Copies | Rastropy | Speedup | Result |
|---|---:|---:|---:|---:|---|---|
| File → Table | 4,489.465 | 4,503.488 | 3,849.839 | 1,208.818 | 3.716× [3.690, 3.783] | Faster |
| Table(rows) | 4,467.148 | 4,481.143 | 3,827.070 | 1,186.414 | 3.769× [3.741, 3.837] | Faster |
| File → FITS columns | 1,763.879 | 1,766.170 | 812.104 | 812.745 | 2.176× [2.149, 2.203] | Faster |
| hdus.close() | 1,751.617 | 1,754.221 | 799.978 | 800.754 | 2.194× [2.167, 2.221] | Faster |

| Repeat checks | Astropy / repeat | Copies / Rastropy for FITS columns |
|---|---:|---:|
| File → Table | 0.996× [0.991232, 1.016484] | Different paths |
| Table(rows) | 0.998× [0.991234, 1.016549] | Different paths |
| File → FITS columns | 1.002× [0.989459, 1.011028] | 1.000× [0.994797, 1.001787] |
| hdus.close() | 1.002× [0.989300, 1.011223] | 1.000× [0.994845, 1.001914] |

| Table steps | Astropy / Copies | Copies / Rastropy |
|---|---|---|
| File → Table | 1.171× [1.162, 1.192] · Faster | 3.177× [3.161, 3.191] · Faster |
| Table(rows) | 1.172× [1.163, 1.193] · Faster | 3.219× [3.202, 3.232] · Faster |

| CPU ms | Astropy | Repeat | Copies | Rastropy | Astropy / Rastropy |
|---|---:|---:|---:|---:|---|
| File → Table | 4,446.998 | 4,460.528 | 3,849.410 | 1,208.736 | 3.682× [3.656, 3.753] |
| Table(rows) | 4,424.683 | 4,438.192 | 3,826.642 | 1,186.334 | 3.733× [3.707, 3.807] |
| File → FITS columns | 1,751.734 | 1,751.130 | 812.044 | 812.676 | 2.162× [2.140, 2.180] |
| hdus.close() | 1,739.866 | 1,739.100 | 799.924 | 800.687 | 2.179× [2.158, 2.198] |

## Peak memory

Process high-water marks include mapped pages, both imports, warm-ups
and validation. They cannot isolate the extra memory for one method.

| Input | Astropy MiB | Repeat MiB | Copies MiB | Rastropy MiB | File bytes |
|---|---:|---:|---:|---:|---:|
| DR12 prefix | 86.4 | 86.8 | 90.2 | 90.1 | 3,493,440 |
| DR12 superset | 364.3 | 363.6 | 368.2 | 367.0 | 115,951,680 |
| DR16 main | 3,993.8 | 3,994.7 | 3,999.1 | 3,996.5 | 1,718,484,480 |
| DR16 superset | 5,564.8 | 5,565.7 | 5,570.0 | 5,567.9 | 2,482,200,000 |

[Run and binary identifiers](pins.json) · [Record verifier](verify.py)
· [Project tally](../../workflow-timings.md)

The files vary in column count, field width, row stride and text content.
Treat each comparison as a measurement on its own layout and host.
