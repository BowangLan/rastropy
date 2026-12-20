# SDSS scripts from Python launch to exit

[Design](METHOD.md) · [Source revision](https://github.com/BowangLan/rastropy/commit/3101479c3d841a9a0bc617160906099b3e6989fa) ·
[Hosted runs](https://github.com/BowangLan/rastropy/actions/runs/50564664164) · [Interactive chart](compare.html)

Each row starts three new Python processes per round, all pinned to one
logical CPU. Astropy and the control run the original file directly.
Rastropy runs that file through the scope launcher. The clock includes
startup, imports, file I/O, analysis, output and interpreter shutdown.
The filesystem cache is warm. Each row has its own host and baseline.

## Median wall times in seconds

| Script | Selection | Astropy | Rastropy | Repeat | Astropy / Rastropy, 95% interval | Verdict |
|---|---|---:|---:|---:|---:|---|
| [20 sky maps](maps.json) | 431,105 spectra binned | 0.25328 | 0.24239 | 0.25397 | 1.045× [1.041, 1.048] | No clear change |
| [Jackknife · 1 bin](medium.json) | 7,441 spectra | 1.13777 | 0.60685 | 1.13803 | 1.870× [1.864, 1.889] | 1.87× faster · 46.5% less time |
| [Jackknife · 8 bins](large.json) | 55,027 spectra | 8.52809 | 0.76619 | 8.53045 | 11.141× [11.125, 11.164] | 11.14× faster · 91.0% less time |
| [Jackknife · 199 bins](super.json) | 283,225 spectra | 24.04281 | 1.09322 | 24.04855 | 21.942× [21.840, 22.004] | 21.94× faster · 95.4% less time |

## Controls and output checks

| Script | CPU | Astropy / repeat, 95% interval | Files | Output bytes | Rust calls in warmup |
|---|---|---:|---:|---:|---:|
| 20 sky maps | Intel(R) Xeon(R) 6975P-C | 0.997× [0.995, 1.002] | 20 | 5,299,200 | 40 |
| Jackknife · 1 bin | AMD EPYC 9V74 80-Core Processor | 1.001× [0.995, 1.008] | 1 | 887 | 3 |
| Jackknife · 8 bins | Intel(R) Xeon(R) Platinum 8370C CPU @ 2.80GHz | 1.000× [0.998, 1.002] | 1 | 3,538 | 24 |
| Jackknife · 199 bins | INTEL(R) XEON(R) PLATINUM 8573C | 1.000× [0.999, 1.002] | 1 | 75,519 | 597 |

The first three processes warm up each case. All 24 scored rounds are
retained. The table reports the median ratio within paired rounds, which
may differ slightly from the ratio of column medians. Intervals use
10,000 whole-round bootstrap samples. The full stock repeat interval must
fit within 0.95 to 1.05. A gain requires a median above 1.05 and a lower
endpoint above one. The map estimate has an interval above one but falls
below the practical threshold.

All 300 launches matched the corresponding stock output fingerprint.
The runner checks file names, file bytes and both output streams. The
accelerated warmup recorded 20 copies and 20 strips for the maps. Each
jackknife bin recorded a mean, median and standard deviation. There was
no tracing during the scored rounds. The public records contain digests,
not the files themselves. [Replay the stock scripts](check_outputs.py)
to compare them with both the earlier independent output records and
the hosted directory fingerprints.

These timings describe the programs and machines listed here. They
cannot determine how much of the time came from startup alone. Earlier
in-process measurements have different machines and timing boundaries.
The data provide no new votes in the ten-project workflow comparison.
