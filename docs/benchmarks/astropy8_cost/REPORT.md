# Astropy 8.0.3 and Rastropy on three platforms

[Methods](METHOD.md) · [Offline comparison](compare.html) · [Reproduce](README.md)

<picture>
  <source media="(max-width: 640px)" srcset="comparison-mobile.svg">
  <img src="comparison.svg" alt="Linux x86-64, One eclipse search. Astropy 165.1 s, Rastropy 12.4 s. 13.34× faster. Linux x86-64, Infrared FITS to CSV. Astropy 939 ms, Rastropy 218 ms. 4.32× faster. Linux ARM64, One eclipse search. Astropy 201.8 s, Rastropy 185.2 s. 1.09× faster. Linux ARM64, Infrared FITS to CSV. Astropy 1,561 ms, Rastropy 309 ms. 5.05× faster. Apple Silicon, One eclipse search. Astropy 135.2 s, Rastropy 129.5 s. Unstable repeats. Apple Silicon, Infrared FITS to CSV. Astropy 1,330 ms, Rastropy 350 ms. 3.87× faster.">
</picture>

## CPU time

The two complete workloads include the eclipse search or the infrared pipeline.
The final table isolates the Bayesian Blocks calls within that pipeline.
Values are medians of eight rounds. A positive paired saving favors Rastropy.

### Eclipse search · CPU time (s)

| Platform | Astropy | Rastropy | Time saved | 95% interval for saving | Ratio | 95% interval for ratio |
|---|---:|---:|---:|---:|---:|---:|
| Linux x86-64 | 165.102 | 12.392 | +152.729 | 152.529 to 153.033 | 13.339× (faster) | 13.133 to 13.424 |
| Linux ARM64 | 201.785 | 185.189 | +16.611 | 16.308 to 17.422 | 1.090× (faster) | 1.088 to 1.094 |
| Apple Silicon | 135.224 | 129.478 | +7.567 | 6.076 to 9.390 | Withheld | — |

### FITS to CSV · CPU time (ms)

| Platform | Astropy | Rastropy | Time saved | 95% interval for saving | Ratio | 95% interval for ratio |
|---|---:|---:|---:|---:|---:|---:|
| Linux x86-64 | 939.239 | 217.548 | +721.722 | 717.209 to 725.214 | 4.316× (faster) | 4.292 to 4.336 |
| Linux ARM64 | 1,561.210 | 309.267 | +1,252.171 | 1246.098 to 1266.179 | 5.046× (faster) | 5.025 to 5.099 |
| Apple Silicon | 1,330.191 | 349.616 | +980.372 | 942.558 to 1025.937 | 3.866× (faster) | 3.725 to 4.050 |

### Blocks fits only · CPU time (ms)

| Platform | Astropy | Rastropy | Time saved | 95% interval for saving | Ratio | 95% interval for ratio |
|---|---:|---:|---:|---:|---:|---:|
| Linux x86-64 | 731.322 | 11.325 | +719.988 | 716.153 to 723.154 | 64.286× (faster) | 64.102 to 65.182 |
| Linux ARM64 | 1,271.355 | 18.630 | +1,252.682 | 1251.287 to 1267.313 | 68.328× (faster) | 67.809 to 69.280 |
| Apple Silicon | 989.548 | 12.991 | +976.382 | 934.560 to 1012.018 | Withheld | — |

## Did the methods find the same signals?

Yes, on the same machine. We checked both outputs on every visit, including warm-ups.
Each job used its own local Astropy reference. A check covers scientific results,
input arrays, method restoration, warnings, field layouts and Rust dispatch.

- **Eclipse search.** The two methods returned identical arrays on each host.
  Both equal maxima contained the same 15 ZTF observations. The first fell
  1.22 frequency steps from the published period. That misses the one-step cutoff.
  The second was 0.22 steps away. Faster evaluation preserved that ambiguity.
  Each periodogram also matched the earlier [Astropy 7 calculation](../release_replay/README.md)
  for the same target architecture. The last bits of some transit times still
  differ between x86 and ARM. No cross-version speedup follows from this check.
- **Infrared search.** We checked 317,755 exposures from 823 sources,
  805 eligible hosts, 1,610 single-band fits and all 13,349 edges on every visit.
  Each timed CSV matched the independent installation check byte-for-byte.
  Each host used its own prepared inputs for both solvers.

### How much did the stored predictions vary between installations?

The public **download** check ran on all three Python versions on all three
machines. Only Python 3.12 supplied timing samples. The nine checks produced
3 distinct fingerprints for prepared visits, 1 for block
edges and 3 for prediction CSVs. We compared each of the 36
pairs of files by source identifier. The maximum count below is over pairs,
so counts in different columns need not occur together.

| Observable | Largest difference between two files |
|---|---:|
| Rows with any changed field | 77 of 823 |
| Visit count | 0 sources |
| Variability cut | 0 sources |
| Start or end, counted separately | 0 starts, 0 ends |
| Band peak time | 0 W1, 0 W2 |
| Predicted date | 0 sources |
| Score | 77 sources |
| Largest absolute score difference where both exist | 1.0516032e-12 |
| Values present in just one file | 0 cells |

The variability flag is separate from the detection of adjacent excesses in
both bands. The sample was selected for known flares. The count of detections
cannot establish the false-positive rate in the full sky.

## Elapsed time

The two complete workloads include the eclipse search or the infrared pipeline.
The final table isolates the Bayesian Blocks calls within that pipeline.
Values are medians of eight rounds. A positive paired saving favors Rastropy.

### Eclipse search · Elapsed time (s)

| Platform | Astropy | Rastropy | Time saved | 95% interval for saving | Ratio | 95% interval for ratio |
|---|---:|---:|---:|---:|---:|---:|
| Linux x86-64 | 165.112 | 12.393 | +152.738 | 152.538 to 153.043 | 13.339× (faster) | 13.132 to 13.423 |
| Linux ARM64 | 201.782 | 185.187 | +16.611 | 16.305 to 17.421 | 1.090× (faster) | 1.088 to 1.094 |
| Apple Silicon | 135.478 | 129.690 | +7.566 | 6.067 to 9.630 | Withheld | — |

### FITS to CSV · Elapsed time (ms)

| Platform | Astropy | Rastropy | Time saved | 95% interval for saving | Ratio | 95% interval for ratio |
|---|---:|---:|---:|---:|---:|---:|
| Linux x86-64 | 939.316 | 217.576 | +721.769 | 717.280 to 725.258 | 4.316× (faster) | 4.292 to 4.335 |
| Linux ARM64 | 1,561.249 | 309.272 | +1,252.228 | 1246.101 to 1266.191 | 5.046× (faster) | 5.025 to 5.099 |
| Apple Silicon | 1,338.743 | 353.465 | +992.987 | 931.678 to 1028.601 | Withheld | — |

### Blocks fits only · Elapsed time (ms)

| Platform | Astropy | Rastropy | Time saved | 95% interval for saving | Ratio | 95% interval for ratio |
|---|---:|---:|---:|---:|---:|---:|
| Linux x86-64 | 731.374 | 11.327 | +720.028 | 716.216 to 723.215 | 64.278× (faster) | 64.086 to 65.169 |
| Linux ARM64 | 1,271.395 | 18.631 | +1,252.719 | 1251.306 to 1267.340 | 68.322× (faster) | 67.805 to 69.273 |
| Apple Silicon | 1,000.976 | 12.991 | +986.792 | 934.627 to 1014.318 | Withheld | — |

## How repeatable were the timings?

Intervals below compare Astropy with an independent Astropy control and
Rastropy with an independent Rastropy control. Each ratio uses the same
eight matched rounds. Both 95% intervals must fit within 0.95 to 1.05.
A failed check withholds a speedup even if the two medians are far apart.
The comparison uses the unrounded limits. These intervals characterize
the recorded rounds on one runner, excluding variation between machines.

| Platform | Workload | Clock | Astropy control | Rastropy control | Decision |
|---|---|---|---:|---:|---|
| Linux x86-64 | Eclipse search | CPU time | 0.99707 to 1.00270 | 0.99693 to 1.01980 | Faster |
| Linux x86-64 | Eclipse search | Elapsed time | 0.99706 to 1.00270 | 0.99692 to 1.01980 | Faster |
| Linux x86-64 | FITS to CSV | CPU time | 0.99884 to 1.01015 | 0.99541 to 1.00148 | Faster |
| Linux x86-64 | FITS to CSV | Elapsed time | 0.99839 to 1.01019 | 0.99548 to 1.00144 | Faster |
| Linux x86-64 | Blocks fits only | CPU time | 0.99810 to 1.01417 | 0.99783 to 1.00588 | Faster |
| Linux x86-64 | Blocks fits only | Elapsed time | 0.99751 to 1.01420 | 0.99786 to 1.00597 | Faster |
| Linux ARM64 | Eclipse search | CPU time | 0.99956 to 0.99992 | 0.99258 to 1.00362 | Faster |
| Linux ARM64 | Eclipse search | Elapsed time | 0.99955 to 0.99991 | 0.99258 to 1.00362 | Faster |
| Linux ARM64 | FITS to CSV | CPU time | 0.99253 to 1.00415 | 0.99913 to 1.00618 | Faster |
| Linux ARM64 | FITS to CSV | Elapsed time | 0.99254 to 1.00414 | 0.99915 to 1.00608 | Faster |
| Linux ARM64 | Blocks fits only | CPU time | 0.99137 to 1.00436 | 0.99392 to 1.00686 | Faster |
| Linux ARM64 | Blocks fits only | Elapsed time | 0.99139 to 1.00440 | 0.99387 to 1.00699 | Faster |
| Apple Silicon | Eclipse search | CPU time | 0.94103 to 1.00261 | 0.97573 to 1.00020 | Withheld |
| Apple Silicon | Eclipse search | Elapsed time | 0.94049 to 1.00390 | 0.97601 to 1.00059 | Withheld |
| Apple Silicon | FITS to CSV | CPU time | 0.97474 to 1.03250 | 0.96545 to 1.03009 | Faster |
| Apple Silicon | FITS to CSV | Elapsed time | 0.97411 to 1.05122 | 0.94266 to 1.03468 | Withheld |
| Apple Silicon | Blocks fits only | CPU time | 0.96258 to 1.04225 | 0.74009 to 1.01076 | Withheld |
| Apple Silicon | Blocks fits only | Elapsed time | 0.96129 to 1.04462 | 0.73726 to 1.01083 | Withheld |

Ratios compare Astropy to Rastropy within each matched round. The median
of the ratios can differ from the ratio of the displayed medians. The same
applies to differences. Intervals resample all four visits together,
10,000 times. See the [frozen decision rules](METHOD.md),
[individual visits](visits.csv) including warm-ups and [full-precision
estimates](estimates.csv). The audit CSV retains unqualified ratios for
recomputation. Use its decision column before quoting a result.

## CPU and memory

These jobs used the same Python, NumPy and Astropy versions.
The Linux jobs bound each process to one logical CPU. The Apple
Silicon job used one worker without binding it to a particular core.
Compare the two methods on a machine. Differences in operating system,
CPU and concurrent load rule out ranking the three platforms.

| Job | Processor or CPU identifier | Kernel | Logical CPU |
|---|---|---|---|
| [Linux x86-64](https://github.com/BowangLan/rastropy/actions/runs/50726042084/job/156529012738) | AMD EPYC 9V45 96-Core Processor | 7.0.0-1020-azure | 0 |
| [Linux ARM64](https://github.com/BowangLan/rastropy/actions/runs/50726042084/job/156529012987) | CPU implementer 0x41 / CPU architecture 8 / CPU variant 0x0 / CPU part 0xd49 / CPU revision 0 | 7.0.0-1020-azure | 0 |
| [Apple Silicon](https://github.com/BowangLan/rastropy/actions/runs/50726042084/job/156529013122) | Apple M1 (Virtual) | 24.6.0 | Unbound |

Process peak resident memory in MiB includes setup through the end of
each complete workload. The fit interval has no separate memory estimate.
The maximum is taken over the eight scored visits of each primary arm.

| Platform | Workload | Astropy median | Rastropy median | Astropy max | Rastropy max |
|---|---|---:|---:|---:|---:|
| Linux x86-64 | FITS to CSV | 206.0 | 206.0 | 206.0 | 206.0 |
| Linux x86-64 | Eclipse search | 520.2 | 586.0 | 520.3 | 586.1 |
| Linux ARM64 | FITS to CSV | 198.2 | 198.2 | 198.2 | 198.2 |
| Linux ARM64 | Eclipse search | 515.1 | 575.8 | 518.1 | 576.2 |
| Apple Silicon | FITS to CSV | 140.8 | 136.3 | 146.6 | 149.9 |
| Apple Silicon | Eclipse search | 512.5 | 605.2 | 512.9 | 605.7 |

## Downloads and provenance

The jobs ran [the published wheels](https://github.com/BowangLan/rastropy/releases/tag/timeseries8-20261221-7e4200f)
using [this measurement checkout](https://github.com/BowangLan/rastropy/tree/bbc9e4f602ef00c17d73f287f457ffd6c625b9e0).
[Archive checksums](downloads.json) bind the job, downloaded records and CSVs.
Each journal contains one warm-up round and eight scored rounds of four
visits each. Each journal contains both CPU and elapsed times.

| Runner | Installation checks | Timed infrared | Timed eclipse |
|---|---|---|---|
| Linux x86-64 | [3.11.18](x86/3.11/public.json) · [3.12.16](x86/3.12/public.json) · [3.13.18](x86/3.13/public.json) | [36 visits](x86/infrared/journal.jsonl) | [36 visits](x86/j1637/journal.jsonl) |
| Linux ARM64 | [3.11.18](arm/3.11/public.json) · [3.12.16](arm/3.12/public.json) · [3.13.18](arm/3.13/public.json) | [36 visits](arm/infrared/journal.jsonl) | [36 visits](arm/j1637/journal.jsonl) |
| Apple Silicon | [3.11.9](apple/3.11/public.json) · [3.12.16](apple/3.12/public.json) · [3.13.17](apple/3.13/public.json) | [36 visits](apple/infrared/journal.jsonl) | [36 visits](apple/j1637/journal.jsonl) |
