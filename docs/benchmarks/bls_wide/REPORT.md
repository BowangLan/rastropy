# Eight matched rounds per machine

[Methods](METHOD.md) · [Jobs](records.json) · [All recorded times](visits.csv)

The primary result sums time across all four settings inside each worker, then takes paired ratios. Other rows check individual settings. Times are medians in seconds. Ratios compare AVX2 with AVX-512. Control columns show the 95% intervals for each implementation against its repeat. Every job used one logical CPU.

## [AMD EPYC 9V74](https://github.com/BowangLan/rastropy/actions/runs/50798040691/job/156764789376)

Full CPU identifier `AMD EPYC 9V74 80-Core Processor`. 26 native tests passed. [Journal](evidence/host0/journal.jsonl) · [Reference arrays and masks, by digest](evidence/host0/cases00.json.xz)

### CPU time

| Settings | AVX2 | AVX-512 | Speed ratio (95%) | AVX2 repeat | AVX-512 repeat | Time saved in ms (95%) | Result |
|---|---:|---:|---:|---:|---:|---:|---|
| All four searches | 5.0208 | 4.7013 | 1.0742 (1.062 – 1.086) | 0.994 – 1.013 | 0.992 – 0.999 | 346.9 (290.0 – 409.6) | Faster |
| Equal · likelihood | 1.1163 | 1.0959 | 1.0190 (1.007 – 1.046) | 0.998 – 1.014 | 0.978 – 1.005 | 20.7 (7.3 – 49.0) | Inconclusive |
| Equal · depth SNR | 1.1942 | 1.1298 | 1.0555 (1.045 – 1.069) | 0.996 – 1.010 | 0.990 – 1.016 | 62.8 (51.3 – 77.9) | Faster |
| Errors · likelihood | 1.3421 | 1.2005 | 1.1236 (1.106 – 1.135) | 0.988 – 1.011 | 0.991 – 1.008 | 147.3 (127.9 – 161.8) | Faster |
| Errors · depth SNR | 1.3692 | 1.2644 | 1.0807 (1.073 – 1.086) | 0.990 – 1.012 | 0.988 – 0.998 | 102.9 (92.8 – 108.3) | Faster |

### Elapsed time

| Settings | AVX2 | AVX-512 | Speed ratio (95%) | AVX2 repeat | AVX-512 repeat | Time saved in ms (95%) | Result |
|---|---:|---:|---:|---:|---:|---:|---|
| All four searches | 5.0205 | 4.7010 | 1.0742 (1.061 – 1.085) | 0.994 – 1.014 | 0.992 – 1.000 | 346.9 (288.2 – 404.1) | Faster |
| Equal · likelihood | 1.1162 | 1.0959 | 1.0189 (1.007 – 1.046) | 0.998 – 1.017 | 0.978 – 1.005 | 20.6 (7.4 – 50.1) | Inconclusive |
| Equal · depth SNR | 1.1941 | 1.1297 | 1.0555 (1.045 – 1.069) | 0.996 – 1.009 | 0.990 – 1.016 | 62.7 (51.4 – 77.8) | Faster |
| Errors · likelihood | 1.3420 | 1.2004 | 1.1236 (1.103 – 1.135) | 0.988 – 1.011 | 0.991 – 1.011 | 147.3 (124.0 – 161.8) | Faster |
| Errors · depth SNR | 1.3691 | 1.2643 | 1.0807 (1.072 – 1.086) | 0.990 – 1.012 | 0.988 – 0.998 | 101.8 (92.8 – 108.3) | Faster |

| Scored processes | Median peak MiB | Highest peak MiB |
|---|---:|---:|
| avx2 | 90.8 | 90.8 |
| control | 90.9 | 90.9 |
| wide | 90.9 | 90.9 |
| repeat | 91.0 | 91.0 |

Process peak includes imports and validation. `control` repeats `avx2` and `repeat` repeats `wide`.

## [Intel Xeon 8573C · A](https://github.com/BowangLan/rastropy/actions/runs/50798040691/job/156764788940)

Full CPU identifier `INTEL(R) XEON(R) PLATINUM 8573C`. 26 native tests passed. [Journal](evidence/host1/journal.jsonl) · [Reference arrays and masks, by digest](evidence/host1/cases00.json.xz)

### CPU time

| Settings | AVX2 | AVX-512 | Speed ratio (95%) | AVX2 repeat | AVX-512 repeat | Time saved in ms (95%) | Result |
|---|---:|---:|---:|---:|---:|---:|---|
| All four searches | 5.9011 | 5.6454 | 1.0477 (1.042 – 1.059) | 0.983 – 1.006 | 0.989 – 1.009 | 268.1 (237.1 – 330.5) | Inconclusive |
| Equal · likelihood | 1.3503 | 1.3398 | 1.0079 (1.003 – 1.021) | 0.990 – 1.012 | 0.991 – 1.014 | 10.5 (3.8 – 28.0) | Inconclusive |
| Equal · depth SNR | 1.3919 | 1.3456 | 1.0454 (1.033 – 1.049) | 0.985 – 1.017 | 0.986 – 1.022 | 61.3 (45.1 – 64.7) | Inconclusive |
| Errors · likelihood | 1.5660 | 1.4769 | 1.0652 (1.052 – 1.076) | 0.984 – 1.003 | 0.989 – 1.012 | 96.0 (77.2 – 112.2) | Faster |
| Errors · depth SNR | 1.5924 | 1.4842 | 1.0702 (1.061 – 1.081) | 0.975 – 1.007 | 0.981 – 1.007 | 104.1 (91.2 – 120.3) | Faster |

### Elapsed time

| Settings | AVX2 | AVX-512 | Speed ratio (95%) | AVX2 repeat | AVX-512 repeat | Time saved in ms (95%) | Result |
|---|---:|---:|---:|---:|---:|---:|---|
| All four searches | 5.9008 | 5.6479 | 1.0477 (1.041 – 1.059) | 0.983 – 1.006 | 0.989 – 1.010 | 268.1 (231.7 – 330.6) | Inconclusive |
| Equal · likelihood | 1.3503 | 1.3397 | 1.0079 (1.002 – 1.021) | 0.987 – 1.012 | 0.991 – 1.018 | 10.5 (2.9 – 28.1) | Inconclusive |
| Equal · depth SNR | 1.3919 | 1.3455 | 1.0454 (1.033 – 1.049) | 0.985 – 1.017 | 0.982 – 1.022 | 61.3 (45.0 – 64.6) | Inconclusive |
| Errors · likelihood | 1.5660 | 1.4769 | 1.0652 (1.052 – 1.076) | 0.984 – 1.003 | 0.989 – 1.012 | 96.0 (77.2 – 112.2) | Faster |
| Errors · depth SNR | 1.5923 | 1.4842 | 1.0702 (1.061 – 1.081) | 0.975 – 1.007 | 0.981 – 1.007 | 104.1 (91.2 – 120.3) | Faster |

| Scored processes | Median peak MiB | Highest peak MiB |
|---|---:|---:|
| avx2 | 92.1 | 92.3 |
| control | 92.2 | 92.3 |
| wide | 92.2 | 92.3 |
| repeat | 92.3 | 92.4 |

Process peak includes imports and validation. `control` repeats `avx2` and `repeat` repeats `wide`.

## [Intel Xeon 8573C · B](https://github.com/BowangLan/rastropy/actions/runs/50798040691/job/156764789407)

Full CPU identifier `INTEL(R) XEON(R) PLATINUM 8573C`. 26 native tests passed. [Journal](evidence/host2/journal.jsonl) · [Reference arrays and masks, by digest](evidence/host2/cases00.json.xz)

### CPU time

| Settings | AVX2 | AVX-512 | Speed ratio (95%) | AVX2 repeat | AVX-512 repeat | Time saved in ms (95%) | Result |
|---|---:|---:|---:|---:|---:|---:|---|
| All four searches | 6.1431 | 5.8281 | 1.0533 (1.041 – 1.061) | 0.990 – 1.005 | 0.985 – 1.015 | 309.0 (241.9 – 354.1) | Faster |
| Equal · likelihood | 1.4101 | 1.3919 | 1.0118 (1.003 – 1.023) | 0.995 – 1.019 | 1.000 – 1.009 | 16.5 (4.0 – 32.3) | Inconclusive |
| Equal · depth SNR | 1.4582 | 1.3865 | 1.0532 (1.022 – 1.065) | 0.983 – 1.019 | 0.981 – 1.018 | 73.8 (31.0 – 88.6) | Faster |
| Errors · likelihood | 1.6293 | 1.5221 | 1.0696 (1.059 – 1.077) | 0.982 – 1.015 | 0.984 – 1.015 | 106.6 (88.8 – 114.7) | Faster |
| Errors · depth SNR | 1.6482 | 1.5290 | 1.0717 (1.069 – 1.087) | 0.985 – 1.012 | 0.982 – 1.019 | 110.5 (104.7 – 132.3) | Faster |

### Elapsed time

| Settings | AVX2 | AVX-512 | Speed ratio (95%) | AVX2 repeat | AVX-512 repeat | Time saved in ms (95%) | Result |
|---|---:|---:|---:|---:|---:|---:|---|
| All four searches | 6.1426 | 5.8276 | 1.0533 (1.042 – 1.061) | 0.990 – 1.005 | 0.985 – 1.015 | 308.9 (245.1 – 354.1) | Faster |
| Equal · likelihood | 1.4100 | 1.3918 | 1.0118 (1.003 – 1.023) | 0.995 – 1.019 | 1.000 – 1.009 | 16.5 (4.0 – 32.3) | Inconclusive |
| Equal · depth SNR | 1.4581 | 1.3864 | 1.0532 (1.022 – 1.065) | 0.983 – 1.019 | 0.981 – 1.018 | 73.8 (31.0 – 88.5) | Faster |
| Errors · likelihood | 1.6292 | 1.5220 | 1.0697 (1.059 – 1.076) | 0.983 – 1.015 | 0.981 – 1.015 | 106.6 (91.4 – 114.7) | Faster |
| Errors · depth SNR | 1.6481 | 1.5289 | 1.0717 (1.069 – 1.087) | 0.985 – 1.012 | 0.982 – 1.019 | 110.5 (104.6 – 132.3) | Faster |

| Scored processes | Median peak MiB | Highest peak MiB |
|---|---:|---:|
| avx2 | 92.0 | 92.2 |
| control | 92.2 | 92.3 |
| wide | 92.2 | 92.3 |
| repeat | 92.3 | 92.4 |

Process peak includes imports and validation. `control` repeats `avx2` and `repeat` repeats `wide`.
