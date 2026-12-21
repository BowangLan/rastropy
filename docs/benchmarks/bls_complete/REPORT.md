# Complete period grids, two Rust builds

[Read the results](README.md) · [Study design](METHOD.md) ·
[Additional job](SIX.md) · [Raw visit times](visits.csv) ·
[Estimates and controls](estimates.json)

## Which machines contributed?

| Job | CPU | Systems | Visits | Native tests | Journal |
|---|---|---:|---:|---:|---|
| [host0](https://github.com/BowangLan/rastropy/actions/runs/50807644294/job/156797371600) | [Intel(R) Xeon(R) 6973P-C](evidence/host0/hardware.json) | 7 | 112 | 26 | [raw visits](evidence/host0/journal.jsonl) |
| [host1](https://github.com/BowangLan/rastropy/actions/runs/50807644294/job/156797371583) | [INTEL(R) XEON(R) PLATINUM 8573C](evidence/host1/hardware.json) | 7 | 112 | 26 | [raw visits](evidence/host1/journal.jsonl) |
| [host2](https://github.com/BowangLan/rastropy/actions/runs/50807644294/job/156797371533) | [AMD EPYC 9V74 80-Core Processor](evidence/host2/hardware.json) | 7 | 112 | 26 | [raw visits](evidence/host2/journal.jsonl) |
| [host3](https://github.com/BowangLan/rastropy/actions/runs/50807644294/job/156797371082) | [INTEL(R) XEON(R) PLATINUM 8573C](evidence/host3/hardware.json) | 6 | 96 | 26 | [raw visits](evidence/host3/journal.jsonl) |
| [host4](https://github.com/BowangLan/rastropy/actions/runs/50807644294/job/156797371851) | [AMD EPYC 7763 64-Core Processor](evidence/host4/hardware.json) | 0 | 0 | — | unsupported |
| [six1](https://github.com/BowangLan/rastropy/actions/runs/50814477333/job/156820769948) | [AMD EPYC 9V74 80-Core Processor](evidence/six1/hardware.json) | 6 | 96 | 26 | [raw visits](evidence/six1/journal.jsonl) |

Job 4 of the original run lacked AVX-512F. The original result therefore
covers 27 systems. The six unmeasured systems ran in a separate job,
with the same build inputs, source revision, settings and order.
The 33-system result combines the two allocations. No measured system
was replaced. Each visit reads one system, builds both grids, fits
both bands and selects the first peaks and their masks on one CPU.
Elapsed time adds the individual intervals across hosts.

All four arms matched the original Astropy results for every setting.
The archived arrays use SHA-256 commitments. Replaying the tied peaks
checks their numerical values, order and selected detections. The
number of maxima across both bands varies by score and weight.
Equal · likelihood 123, Equal · depth SNR 117, Errors · likelihood 76, Errors · depth SNR 78.

## How to read the tables

All times and peak memory appear in the same order, **AVX2 / AVX2
repeat / AVX-512 / AVX-512 repeat**. Memory is the highest process
peak, including setup and validation. CPU and elapsed clocks exclude
those stages. Every row includes the same stars on both sides.

The **totals** ratio divides the two primary sums. The **median**
treats each star's ratio equally. Numbers in parentheses give
95% intervals from 10,000 paired resamples of stars within job.
For each estimator, both primary-to-repeat intervals must stay in
0.95–1.05. The [decision rule](METHOD.md#decision-rule) also requires
a speedup above 1.05 with a lower bound above 1. The combined
four-setting total is descriptive. The intervals describe these
stars on these particular hosts. They do not measure host variation
or predict survey-wide performance.

## Original allocation

27 systems · 432 visits

| Search | CPU min | Elapsed min | Peak MiB |
|---|---:|---:|---:|
| Equal · likelihood | 15.829 / 15.875 / 15.914 / 15.770 | 15.832 / 15.879 / 15.917 / 15.774 | 1071.6 / 1070.7 / 1071.8 / 1070.8 |
| Equal · depth SNR | 16.650 / 16.528 / 16.139 / 16.025 | 16.654 / 16.531 / 16.142 / 16.028 | 1071.4 / 1071.4 / 1071.3 / 1071.3 |
| Errors · likelihood | 18.436 / 18.361 / 16.918 / 16.958 | 18.439 / 18.365 / 16.922 / 16.962 | 1071.3 / 1070.6 / 1071.3 / 1070.6 |
| Errors · depth SNR | 18.462 / 18.468 / 17.140 / 17.088 | 18.466 / 18.472 / 17.144 / 17.092 | 1071.7 / 1070.5 / 1071.8 / 1070.9 |
| All four searches | 69.377 / 69.232 / 66.110 / 65.841 | 69.391 / 69.247 / 66.125 / 65.855 | 1071.7 / 1071.4 / 1071.8 / 1071.3 |

### CPU ratios

| Search | Estimate | AVX2 ÷ AVX-512 | AVX2 repeat | AVX-512 repeat |
|---|---|---:|---:|---:|
| Equal · likelihood | Totals | Inconclusive · 0.9946 (0.9873–1.0028) | 0.9971 (0.9913–1.0027) | 1.0091 (1.0004–1.0188) |
| Equal · likelihood | Median | Inconclusive · 1.0114 (1.0033–1.0146) | 1.0018 (0.9934–1.0074) | 1.0050 (1.0004–1.0145) |
| Equal · depth SNR | Totals | Inconclusive · 1.0317 (1.0222–1.0407) | 1.0074 (1.0022–1.0126) | 1.0071 (1.0007–1.0161) |
| Equal · depth SNR | Median | Faster · 1.0598 (1.0504–1.0684) | 1.0048 (0.9990–1.0096) | 1.0036 (1.0008–1.0089) |
| Errors · likelihood | Totals | Faster · 1.0897 (1.0808–1.0990) | 1.0041 (0.9975–1.0110) | 0.9976 (0.9919–1.0038) |
| Errors · likelihood | Median | Faster · 1.1019 (1.0920–1.1205) | 1.0003 (0.9965–1.0060) | 0.9962 (0.9894–1.0020) |
| Errors · depth SNR | Totals | Faster · 1.0771 (1.0676–1.0865) | 0.9997 (0.9952–1.0043) | 1.0030 (0.9971–1.0109) |
| Errors · depth SNR | Median | Faster · 1.0967 (1.0906–1.1113) | 0.9992 (0.9942–1.0016) | 1.0005 (0.9967–1.0048) |
| All four searches | Totals | Inconclusive · 1.0494 (1.0430–1.0563) | 1.0021 (0.9994–1.0048) | 1.0041 (1.0008–1.0074) |
| All four searches | Median | Faster · 1.0714 (1.0628–1.0789) | 1.0004 (0.9987–1.0031) | 1.0045 (0.9988–1.0072) |

### Elapsed ratios

| Search | Estimate | AVX2 ÷ AVX-512 | AVX2 repeat | AVX-512 repeat |
|---|---|---:|---:|---:|
| Equal · likelihood | Totals | Inconclusive · 0.9946 (0.9873–1.0028) | 0.9971 (0.9913–1.0027) | 1.0091 (1.0003–1.0188) |
| Equal · likelihood | Median | Inconclusive · 1.0113 (1.0034–1.0147) | 1.0018 (0.9934–1.0071) | 1.0052 (1.0004–1.0143) |
| Equal · depth SNR | Totals | Inconclusive · 1.0317 (1.0222–1.0408) | 1.0074 (1.0023–1.0126) | 1.0071 (1.0006–1.0161) |
| Equal · depth SNR | Median | Faster · 1.0598 (1.0503–1.0686) | 1.0047 (0.9992–1.0095) | 1.0034 (1.0008–1.0088) |
| Errors · likelihood | Totals | Faster · 1.0897 (1.0808–1.0989) | 1.0040 (0.9974–1.0109) | 0.9976 (0.9918–1.0039) |
| Errors · likelihood | Median | Faster · 1.1019 (1.0919–1.1203) | 1.0004 (0.9965–1.0063) | 0.9963 (0.9895–1.0019) |
| Errors · depth SNR | Totals | Faster · 1.0771 (1.0676–1.0865) | 0.9997 (0.9952–1.0043) | 1.0030 (0.9972–1.0109) |
| Errors · depth SNR | Median | Faster · 1.0965 (1.0906–1.1113) | 0.9992 (0.9941–1.0017) | 1.0006 (0.9966–1.0047) |
| All four searches | Totals | Inconclusive · 1.0494 (1.0430–1.0563) | 1.0021 (0.9994–1.0048) | 1.0041 (1.0008–1.0075) |
| All four searches | Median | Faster · 1.0713 (1.0627–1.0788) | 1.0003 (0.9988–1.0031) | 1.0044 (0.9990–1.0073) |

## Separate six-system follow-up

6 systems · 96 visits

| Search | CPU min | Elapsed min | Peak MiB |
|---|---:|---:|---:|
| Equal · likelihood | 3.347 / 3.370 / 3.279 / 3.325 | 3.348 / 3.371 / 3.280 / 3.326 | 1062.8 / 1061.8 / 1062.8 / 1061.8 |
| Equal · depth SNR | 3.632 / 3.616 / 3.408 / 3.359 | 3.633 / 3.617 / 3.409 / 3.360 | 1062.4 / 1062.3 / 1062.3 / 1062.5 |
| Errors · likelihood | 4.729 / 4.738 / 4.248 / 4.228 | 4.730 / 4.739 / 4.249 / 4.229 | 1062.4 / 1061.7 / 1062.7 / 1061.8 |
| Errors · depth SNR | 4.999 / 5.005 / 4.629 / 4.678 | 5.000 / 5.006 / 4.629 / 4.679 | 1062.9 / 1061.7 / 1062.8 / 1061.8 |
| All four searches | 16.708 / 16.730 / 15.564 / 15.590 | 16.711 / 16.733 / 15.567 / 15.594 | 1062.9 / 1062.3 / 1062.8 / 1062.5 |

### CPU ratios

| Search | Estimate | AVX2 ÷ AVX-512 | AVX2 repeat | AVX-512 repeat |
|---|---|---:|---:|---:|
| Equal · likelihood | Totals | Inconclusive · 1.0207 (1.0055–1.0334) | 0.9931 (0.9821–1.0035) | 0.9863 (0.9647–1.0055) |
| Equal · likelihood | Median | Inconclusive · 1.0263 (0.9994–1.0379) | 0.9957 (0.9799–1.0077) | 0.9941 (0.9611–1.0120) |
| Equal · depth SNR | Totals | Faster · 1.0658 (1.0583–1.0797) | 1.0046 (0.9967–1.0114) | 1.0145 (1.0062–1.0224) |
| Equal · depth SNR | Median | Faster · 1.0608 (1.0571–1.0841) | 1.0069 (0.9941–1.0122) | 1.0166 (1.0007–1.0252) |
| Errors · likelihood | Totals | Faster · 1.1134 (1.0997–1.1289) | 0.9981 (0.9924–1.0046) | 1.0047 (0.9971–1.0157) |
| Errors · likelihood | Median | Faster · 1.1098 (1.0936–1.1384) | 0.9963 (0.9907–1.0055) | 1.0025 (0.9951–1.0209) |
| Errors · depth SNR | Totals | Faster · 1.0800 (1.0605–1.1020) | 0.9987 (0.9906–1.0053) | 0.9894 (0.9736–0.9986) |
| Errors · depth SNR | Median | Faster · 1.0970 (1.0588–1.1047) | 1.0030 (0.9856–1.0066) | 0.9955 (0.9736–1.0000) |
| All four searches | Totals | Faster · 1.0735 (1.0650–1.0859) | 0.9987 (0.9958–1.0015) | 0.9983 (0.9874–1.0059) |
| All four searches | Median | Faster · 1.0720 (1.0625–1.0915) | 0.9988 (0.9944–1.0025) | 1.0033 (0.9866–1.0073) |

### Elapsed ratios

| Search | Estimate | AVX2 ÷ AVX-512 | AVX2 repeat | AVX-512 repeat |
|---|---|---:|---:|---:|
| Equal · likelihood | Totals | Inconclusive · 1.0207 (1.0054–1.0334) | 0.9931 (0.9821–1.0034) | 0.9863 (0.9647–1.0054) |
| Equal · likelihood | Median | Inconclusive · 1.0264 (0.9994–1.0379) | 0.9957 (0.9799–1.0075) | 0.9940 (0.9611–1.0119) |
| Equal · depth SNR | Totals | Faster · 1.0658 (1.0583–1.0796) | 1.0045 (0.9968–1.0113) | 1.0146 (1.0063–1.0224) |
| Equal · depth SNR | Median | Faster · 1.0606 (1.0573–1.0841) | 1.0069 (0.9942–1.0120) | 1.0166 (1.0008–1.0252) |
| Errors · likelihood | Totals | Faster · 1.1133 (1.0996–1.1289) | 0.9981 (0.9924–1.0046) | 1.0047 (0.9971–1.0157) |
| Errors · likelihood | Median | Faster · 1.1098 (1.0936–1.1384) | 0.9962 (0.9907–1.0055) | 1.0025 (0.9951–1.0208) |
| Errors · depth SNR | Totals | Faster · 1.0800 (1.0605–1.1020) | 0.9987 (0.9906–1.0052) | 0.9893 (0.9735–0.9986) |
| Errors · depth SNR | Median | Faster · 1.0969 (1.0588–1.1047) | 1.0029 (0.9856–1.0065) | 0.9954 (0.9735–1.0000) |
| All four searches | Totals | Faster · 1.0735 (1.0650–1.0859) | 0.9987 (0.9957–1.0015) | 0.9983 (0.9874–1.0059) |
| All four searches | Median | Faster · 1.0720 (1.0625–1.0916) | 0.9988 (0.9944–1.0024) | 1.0033 (0.9866–1.0072) |

## Combined sample

33 systems · 528 visits

| Search | CPU min | Elapsed min | Peak MiB |
|---|---:|---:|---:|
| Equal · likelihood | 19.176 / 19.245 / 19.193 / 19.095 | 19.180 / 19.250 / 19.197 / 19.099 | 1071.6 / 1070.7 / 1071.8 / 1070.8 |
| Equal · depth SNR | 20.283 / 20.143 / 19.547 / 19.384 | 20.287 / 20.148 / 19.551 / 19.388 | 1071.4 / 1071.4 / 1071.3 / 1071.3 |
| Errors · likelihood | 23.165 / 23.100 / 21.166 / 21.186 | 23.169 / 23.105 / 21.170 / 21.191 | 1071.3 / 1070.6 / 1071.3 / 1070.6 |
| Errors · depth SNR | 23.461 / 23.473 / 21.769 / 21.767 | 23.466 / 23.478 / 21.773 / 21.771 | 1071.7 / 1070.5 / 1071.8 / 1070.9 |
| All four searches | 86.085 / 85.961 / 81.674 / 81.431 | 86.103 / 85.981 / 81.691 / 81.449 | 1071.7 / 1071.4 / 1071.8 / 1071.3 |

### CPU ratios

| Search | Estimate | AVX2 ÷ AVX-512 | AVX2 repeat | AVX-512 repeat |
|---|---|---:|---:|---:|
| Equal · likelihood | Totals | Inconclusive · 0.9991 (0.9923–1.0065) | 0.9964 (0.9912–1.0015) | 1.0052 (0.9968–1.0142) |
| Equal · likelihood | Median | Inconclusive · 1.0142 (1.0072–1.0168) | 0.9994 (0.9934–1.0043) | 1.0039 (0.9997–1.0098) |
| Equal · depth SNR | Totals | Inconclusive · 1.0377 (1.0295–1.0454) | 1.0069 (1.0025–1.0113) | 1.0084 (1.0028–1.0159) |
| Equal · depth SNR | Median | Faster · 1.0598 (1.0579–1.0658) | 1.0053 (1.0004–1.0081) | 1.0044 (1.0019–1.0093) |
| Errors · likelihood | Totals | Faster · 1.0945 (1.0867–1.1025) | 1.0028 (0.9975–1.0084) | 0.9991 (0.9941–1.0044) |
| Errors · likelihood | Median | Faster · 1.1031 (1.0920–1.1165) | 0.9991 (0.9964–1.0037) | 0.9964 (0.9950–1.0038) |
| Errors · depth SNR | Totals | Faster · 1.0778 (1.0689–1.0865) | 0.9995 (0.9955–1.0035) | 1.0001 (0.9943–1.0067) |
| Errors · depth SNR | Median | Faster · 1.0967 (1.0906–1.1019) | 0.9995 (0.9943–1.0027) | 0.9995 (0.9964–1.0010) |
| All four searches | Totals | Faster · 1.0540 (1.0484–1.0600) | 1.0014 (0.9991–1.0036) | 1.0030 (0.9995–1.0063) |
| All four searches | Median | Faster · 1.0714 (1.0653–1.0779) | 1.0003 (0.9980–1.0031) | 1.0045 (0.9995–1.0050) |

### Elapsed ratios

| Search | Estimate | AVX2 ÷ AVX-512 | AVX2 repeat | AVX-512 repeat |
|---|---|---:|---:|---:|
| Equal · likelihood | Totals | Inconclusive · 0.9991 (0.9923–1.0065) | 0.9964 (0.9912–1.0015) | 1.0051 (0.9968–1.0142) |
| Equal · likelihood | Median | Inconclusive · 1.0141 (1.0073–1.0168) | 0.9995 (0.9934–1.0042) | 1.0039 (0.9999–1.0096) |
| Equal · depth SNR | Totals | Inconclusive · 1.0377 (1.0295–1.0454) | 1.0069 (1.0025–1.0113) | 1.0084 (1.0028–1.0159) |
| Equal · depth SNR | Median | Faster · 1.0598 (1.0580–1.0660) | 1.0051 (1.0004–1.0079) | 1.0044 (1.0018–1.0093) |
| Errors · likelihood | Totals | Faster · 1.0944 (1.0867–1.1025) | 1.0028 (0.9974–1.0083) | 0.9990 (0.9941–1.0044) |
| Errors · likelihood | Median | Faster · 1.1030 (1.0919–1.1165) | 0.9991 (0.9964–1.0036) | 0.9964 (0.9949–1.0039) |
| Errors · depth SNR | Totals | Faster · 1.0778 (1.0689–1.0865) | 0.9995 (0.9955–1.0035) | 1.0001 (0.9943–1.0067) |
| Errors · depth SNR | Median | Faster · 1.0965 (1.0906–1.1018) | 0.9996 (0.9945–1.0027) | 0.9995 (0.9963–1.0012) |
| All four searches | Totals | Faster · 1.0540 (1.0484–1.0600) | 1.0014 (0.9991–1.0036) | 1.0030 (0.9995–1.0063) |
| All four searches | Median | Faster · 1.0714 (1.0653–1.0778) | 1.0003 (0.9980–1.0031) | 1.0044 (0.9995–1.0050) |

## Job 0 · Intel(R) Xeon(R) 6973P-C

7 systems · 112 visits

| Search | CPU min | Elapsed min | Peak MiB |
|---|---:|---:|---:|
| Equal · likelihood | 4.309 / 4.325 / 4.550 / 4.434 | 4.310 / 4.326 / 4.550 / 4.435 | 1056.9 / 1055.9 / 1057.0 / 1056.0 |
| Equal · depth SNR | 4.422 / 4.339 / 4.665 / 4.552 | 4.423 / 4.340 / 4.665 / 4.553 | 1056.7 / 1056.7 / 1056.7 / 1056.6 |
| Errors · likelihood | 4.793 / 4.775 / 4.661 / 4.757 | 4.793 / 4.776 / 4.662 / 4.758 | 1056.7 / 1055.8 / 1056.7 / 1056.0 |
| Errors · depth SNR | 4.788 / 4.771 / 4.748 / 4.713 | 4.789 / 4.772 / 4.749 / 4.714 | 1057.0 / 1055.9 / 1056.9 / 1055.9 |
| All four searches | 18.312 / 18.210 / 18.624 / 18.456 | 18.315 / 18.214 / 18.627 / 18.461 | 1057.0 / 1056.7 / 1057.0 / 1056.6 |

### CPU ratios

| Search | Estimate | AVX2 ÷ AVX-512 | AVX2 repeat | AVX-512 repeat |
|---|---|---:|---:|---:|
| Equal · likelihood | Totals | Withheld | 0.9963 (0.9791–1.0139) | 1.0261 (1.0011–1.0559) |
| Equal · likelihood | Median | Inconclusive · 0.9506 (0.9289–0.9560) | 0.9951 (0.9727–1.0158) | 1.0145 (0.9932–1.0373) |
| Equal · depth SNR | Totals | Withheld | 1.0192 (1.0046–1.0333) | 1.0248 (1.0062–1.0541) |
| Equal · depth SNR | Median | Inconclusive · 0.9592 (0.9264–0.9772) | 1.0157 (1.0004–1.0322) | 1.0138 (1.0025–1.0289) |
| Errors · likelihood | Totals | Inconclusive · 1.0282 (1.0147–1.0438) | 1.0037 (0.9830–1.0248) | 0.9799 (0.9694–0.9930) |
| Errors · likelihood | Median | Inconclusive · 1.0385 (1.0058–1.0448) | 0.9991 (0.9708–1.0289) | 0.9796 (0.9656–0.9841) |
| Errors · depth SNR | Totals | Inconclusive · 1.0083 (0.9897–1.0282) | 1.0035 (0.9881–1.0192) | 1.0075 (0.9927–1.0332) |
| Errors · depth SNR | Median | Inconclusive · 1.0163 (0.9926–1.0347) | 0.9943 (0.9859–1.0325) | 0.9967 (0.9906–1.0013) |
| All four searches | Totals | Inconclusive · 0.9832 (0.9737–0.9966) | 1.0056 (0.9969–1.0132) | 1.0091 (1.0032–1.0156) |
| All four searches | Median | Inconclusive · 0.9789 (0.9707–0.9989) | 1.0039 (0.9946–1.0168) | 1.0045 (1.0007–1.0173) |

### Elapsed ratios

| Search | Estimate | AVX2 ÷ AVX-512 | AVX2 repeat | AVX-512 repeat |
|---|---|---:|---:|---:|
| Equal · likelihood | Totals | Withheld | 0.9962 (0.9789–1.0138) | 1.0260 (1.0009–1.0559) |
| Equal · likelihood | Median | Inconclusive · 0.9506 (0.9290–0.9560) | 0.9949 (0.9726–1.0158) | 1.0143 (0.9931–1.0371) |
| Equal · depth SNR | Totals | Withheld | 1.0193 (1.0046–1.0333) | 1.0247 (1.0061–1.0540) |
| Equal · depth SNR | Median | Inconclusive · 0.9592 (0.9264–0.9774) | 1.0158 (1.0004–1.0324) | 1.0138 (1.0025–1.0289) |
| Errors · likelihood | Totals | Inconclusive · 1.0281 (1.0147–1.0437) | 1.0037 (0.9829–1.0247) | 0.9798 (0.9693–0.9931) |
| Errors · likelihood | Median | Inconclusive · 1.0385 (1.0056–1.0448) | 0.9989 (0.9707–1.0289) | 0.9796 (0.9654–0.9838) |
| Errors · depth SNR | Totals | Inconclusive · 1.0083 (0.9898–1.0283) | 1.0035 (0.9881–1.0193) | 1.0074 (0.9926–1.0332) |
| Errors · depth SNR | Median | Inconclusive · 1.0162 (0.9928–1.0348) | 0.9945 (0.9860–1.0323) | 0.9966 (0.9905–1.0012) |
| All four searches | Totals | Inconclusive · 0.9833 (0.9737–0.9966) | 1.0056 (0.9969–1.0131) | 1.0090 (1.0032–1.0155) |
| All four searches | Median | Inconclusive · 0.9790 (0.9707–0.9988) | 1.0038 (0.9945–1.0168) | 1.0045 (1.0007–1.0172) |

## Job 1 · INTEL(R) XEON(R) PLATINUM 8573C

7 systems · 112 visits

| Search | CPU min | Elapsed min | Peak MiB |
|---|---:|---:|---:|
| Equal · likelihood | 3.771 / 3.779 / 3.707 / 3.692 | 3.772 / 3.780 / 3.708 / 3.692 | 1064.4 / 1063.6 / 1064.6 / 1063.5 |
| Equal · depth SNR | 3.954 / 3.944 / 3.706 / 3.707 | 3.955 / 3.945 / 3.706 / 3.708 | 1063.9 / 1064.3 / 1064.2 / 1064.2 |
| Errors · likelihood | 4.355 / 4.333 / 3.924 / 3.941 | 4.355 / 4.334 / 3.925 / 3.942 | 1064.1 / 1064.2 / 1064.3 / 1063.3 |
| Errors · depth SNR | 4.349 / 4.348 / 3.955 / 3.922 | 4.350 / 4.349 / 3.956 / 3.922 | 1064.4 / 1063.4 / 1064.6 / 1063.6 |
| All four searches | 16.429 / 16.404 / 15.291 / 15.261 | 16.433 / 16.408 / 15.295 / 15.265 | 1064.4 / 1064.3 / 1064.6 / 1064.2 |

### CPU ratios

| Search | Estimate | AVX2 ÷ AVX-512 | AVX2 repeat | AVX-512 repeat |
|---|---|---:|---:|---:|
| Equal · likelihood | Totals | Inconclusive · 1.0173 (1.0125–1.0264) | 0.9979 (0.9874–1.0063) | 1.0042 (0.9942–1.0147) |
| Equal · likelihood | Median | Inconclusive · 1.0145 (1.0114–1.0168) | 1.0033 (0.9890–1.0095) | 1.0014 (0.9997–1.0199) |
| Equal · depth SNR | Totals | Faster · 1.0671 (1.0594–1.0748) | 1.0026 (0.9963–1.0086) | 0.9997 (0.9907–1.0080) |
| Equal · depth SNR | Median | Faster · 1.0684 (1.0598–1.0774) | 1.0046 (0.9934–1.0081) | 1.0036 (0.9854–1.0093) |
| Errors · likelihood | Totals | Faster · 1.1099 (1.1002–1.1206) | 1.0051 (1.0008–1.0096) | 0.9955 (0.9907–1.0010) |
| Errors · likelihood | Median | Faster · 1.1104 (1.0939–1.1241) | 1.0037 (1.0001–1.0083) | 0.9962 (0.9872–0.9998) |
| Errors · depth SNR | Totals | Faster · 1.0997 (1.0913–1.1095) | 1.0003 (0.9972–1.0036) | 1.0085 (1.0037–1.0134) |
| Errors · depth SNR | Median | Faster · 1.0967 (1.0928–1.1113) | 0.9996 (0.9958–1.0052) | 1.0124 (1.0005–1.0138) |
| All four searches | Totals | Faster · 1.0744 (1.0675–1.0820) | 1.0015 (0.9988–1.0037) | 1.0019 (0.9981–1.0065) |
| All four searches | Median | Faster · 1.0779 (1.0628–1.0831) | 1.0031 (0.9965–1.0039) | 1.0037 (0.9961–1.0095) |

### Elapsed ratios

| Search | Estimate | AVX2 ÷ AVX-512 | AVX2 repeat | AVX-512 repeat |
|---|---|---:|---:|---:|
| Equal · likelihood | Totals | Inconclusive · 1.0172 (1.0124–1.0265) | 0.9978 (0.9873–1.0062) | 1.0042 (0.9942–1.0148) |
| Equal · likelihood | Median | Inconclusive · 1.0145 (1.0113–1.0168) | 1.0034 (0.9890–1.0095) | 1.0014 (0.9999–1.0197) |
| Equal · depth SNR | Totals | Faster · 1.0672 (1.0593–1.0750) | 1.0025 (0.9963–1.0086) | 0.9997 (0.9907–1.0080) |
| Equal · depth SNR | Median | Faster · 1.0686 (1.0598–1.0775) | 1.0043 (0.9937–1.0079) | 1.0034 (0.9852–1.0093) |
| Errors · likelihood | Totals | Faster · 1.1098 (1.1001–1.1205) | 1.0050 (1.0007–1.0096) | 0.9955 (0.9907–1.0011) |
| Errors · likelihood | Median | Faster · 1.1106 (1.0937–1.1238) | 1.0036 (1.0000–1.0084) | 0.9963 (0.9870–0.9996) |
| Errors · depth SNR | Totals | Faster · 1.0996 (1.0912–1.1095) | 1.0003 (0.9972–1.0037) | 1.0086 (1.0038–1.0135) |
| Errors · depth SNR | Median | Faster · 1.0965 (1.0928–1.1113) | 0.9996 (0.9960–1.0052) | 1.0124 (1.0006–1.0140) |
| All four searches | Totals | Faster · 1.0744 (1.0675–1.0820) | 1.0015 (0.9987–1.0037) | 1.0020 (0.9981–1.0065) |
| All four searches | Median | Faster · 1.0778 (1.0627–1.0831) | 1.0031 (0.9965–1.0040) | 1.0037 (0.9961–1.0095) |

## Job 2 · AMD EPYC 9V74 80-Core Processor

7 systems · 112 visits

| Search | CPU min | Elapsed min | Peak MiB |
|---|---:|---:|---:|
| Equal · likelihood | 3.771 / 3.756 / 3.711 / 3.680 | 3.772 / 3.757 / 3.711 / 3.681 | 1062.7 / 1061.5 / 1062.6 / 1061.6 |
| Equal · depth SNR | 4.086 / 4.080 / 3.795 / 3.793 | 4.087 / 4.081 / 3.796 / 3.794 | 1062.2 / 1062.1 / 1062.2 / 1062.4 |
| Errors · likelihood | 4.708 / 4.704 / 4.106 / 4.100 | 4.709 / 4.705 / 4.107 / 4.101 | 1062.2 / 1061.5 / 1062.2 / 1061.5 |
| Errors · depth SNR | 4.699 / 4.720 / 4.238 / 4.260 | 4.700 / 4.722 / 4.239 / 4.260 | 1062.6 / 1061.4 / 1062.8 / 1061.7 |
| All four searches | 17.264 / 17.260 / 15.850 / 15.833 | 17.268 / 17.264 / 15.854 / 15.836 | 1062.7 / 1062.1 / 1062.8 / 1062.4 |

### CPU ratios

| Search | Estimate | AVX2 ÷ AVX-512 | AVX2 repeat | AVX-512 repeat |
|---|---|---:|---:|---:|
| Equal · likelihood | Totals | Inconclusive · 1.0162 (1.0070–1.0264) | 1.0038 (0.9984–1.0095) | 1.0084 (1.0009–1.0162) |
| Equal · likelihood | Median | Inconclusive · 1.0142 (1.0019–1.0362) | 1.0043 (0.9940–1.0127) | 1.0050 (1.0021–1.0215) |
| Equal · depth SNR | Totals | Faster · 1.0767 (1.0694–1.0843) | 1.0016 (0.9978–1.0052) | 1.0004 (0.9967–1.0045) |
| Equal · depth SNR | Median | Faster · 1.0785 (1.0640–1.0863) | 1.0007 (0.9955–1.0053) | 1.0004 (0.9949–1.0066) |
| Errors · likelihood | Totals | Faster · 1.1467 (1.1283–1.1637) | 1.0009 (0.9932–1.0111) | 1.0014 (0.9954–1.0075) |
| Errors · likelihood | Median | Faster · 1.1611 (1.1278–1.1650) | 0.9986 (0.9912–1.0051) | 1.0020 (0.9959–1.0049) |
| Errors · depth SNR | Totals | Faster · 1.1087 (1.0958–1.1202) | 0.9954 (0.9891–1.0015) | 0.9949 (0.9858–1.0030) |
| Errors · depth SNR | Median | Faster · 1.1132 (1.1019–1.1239) | 0.9989 (0.9884–1.0002) | 0.9971 (0.9852–1.0072) |
| All four searches | Totals | Faster · 1.0892 (1.0808–1.0985) | 1.0002 (0.9975–1.0035) | 1.0011 (0.9974–1.0045) |
| All four searches | Median | Faster · 1.0893 (1.0789–1.1034) | 0.9994 (0.9960–1.0024) | 0.9999 (0.9988–1.0050) |

### Elapsed ratios

| Search | Estimate | AVX2 ÷ AVX-512 | AVX2 repeat | AVX-512 repeat |
|---|---|---:|---:|---:|
| Equal · likelihood | Totals | Inconclusive · 1.0162 (1.0070–1.0264) | 1.0038 (0.9985–1.0094) | 1.0084 (1.0008–1.0162) |
| Equal · likelihood | Median | Inconclusive · 1.0141 (1.0019–1.0362) | 1.0045 (0.9941–1.0126) | 1.0052 (1.0023–1.0215) |
| Equal · depth SNR | Totals | Faster · 1.0766 (1.0694–1.0842) | 1.0015 (0.9978–1.0051) | 1.0005 (0.9967–1.0045) |
| Equal · depth SNR | Median | Faster · 1.0784 (1.0640–1.0865) | 1.0008 (0.9955–1.0051) | 1.0005 (0.9948–1.0068) |
| Errors · likelihood | Totals | Faster · 1.1466 (1.1282–1.1636) | 1.0009 (0.9931–1.0111) | 1.0015 (0.9955–1.0077) |
| Errors · likelihood | Median | Faster · 1.1611 (1.1277–1.1651) | 0.9985 (0.9912–1.0052) | 1.0019 (0.9961–1.0051) |
| Errors · depth SNR | Totals | Faster · 1.1087 (1.0957–1.1201) | 0.9954 (0.9891–1.0014) | 0.9950 (0.9859–1.0031) |
| Errors · depth SNR | Median | Faster · 1.1133 (1.1018–1.1238) | 0.9988 (0.9884–1.0003) | 0.9969 (0.9853–1.0073) |
| All four searches | Totals | Faster · 1.0892 (1.0807–1.0985) | 1.0002 (0.9975–1.0034) | 1.0011 (0.9974–1.0045) |
| All four searches | Median | Faster · 1.0893 (1.0788–1.1034) | 0.9993 (0.9959–1.0023) | 0.9998 (0.9989–1.0050) |

## Job 3 · INTEL(R) XEON(R) PLATINUM 8573C

6 systems · 96 visits

| Search | CPU min | Elapsed min | Peak MiB |
|---|---:|---:|---:|
| Equal · likelihood | 3.978 / 4.014 / 3.947 / 3.965 | 3.978 / 4.015 / 3.947 / 3.965 | 1071.6 / 1070.7 / 1071.8 / 1070.8 |
| Equal · depth SNR | 4.188 / 4.165 / 3.973 / 3.973 | 4.189 / 4.166 / 3.974 / 3.973 | 1071.4 / 1071.4 / 1071.3 / 1071.3 |
| Errors · likelihood | 4.580 / 4.550 / 4.227 / 4.159 | 4.581 / 4.551 / 4.228 / 4.160 | 1071.3 / 1070.6 / 1071.3 / 1070.6 |
| Errors · depth SNR | 4.627 / 4.629 / 4.199 / 4.194 | 4.628 / 4.630 / 4.200 / 4.195 | 1071.7 / 1070.5 / 1071.8 / 1070.9 |
| All four searches | 17.372 / 17.357 / 16.346 / 16.290 | 17.376 / 17.361 / 16.349 / 16.294 | 1071.7 / 1071.4 / 1071.8 / 1071.3 |

### CPU ratios

| Search | Estimate | AVX2 ÷ AVX-512 | AVX2 repeat | AVX-512 repeat |
|---|---|---:|---:|---:|
| Equal · likelihood | Totals | Inconclusive · 1.0078 (0.9889–1.0253) | 0.9909 (0.9838–0.9987) | 0.9955 (0.9778–1.0087) |
| Equal · likelihood | Median | Inconclusive · 1.0192 (0.9863–1.0296) | 0.9904 (0.9814–1.0025) | 0.9994 (0.9706–1.0116) |
| Equal · depth SNR | Totals | Faster · 1.0540 (1.0441–1.0687) | 1.0055 (0.9942–1.0145) | 1.0002 (0.9921–1.0073) |
| Equal · depth SNR | Median | Faster · 1.0515 (1.0419–1.0755) | 1.0085 (0.9914–1.0168) | 0.9988 (0.9877–1.0112) |
| Errors · likelihood | Totals | Faster · 1.0836 (1.0640–1.1076) | 1.0067 (0.9974–1.0201) | 1.0164 (0.9984–1.0361) |
| Errors · likelihood | Median | Withheld | 0.9992 (0.9964–1.0220) | 1.0135 (0.9884–1.0520) |
| Errors · depth SNR | Totals | Faster · 1.1019 (1.0809–1.1219) | 0.9995 (0.9950–1.0051) | 1.0011 (0.9917–1.0133) |
| Errors · depth SNR | Median | Faster · 1.1116 (1.0762–1.1273) | 0.9992 (0.9931–1.0062) | 0.9973 (0.9889–1.0180) |
| All four searches | Totals | Faster · 1.0628 (1.0492–1.0765) | 1.0008 (0.9971–1.0060) | 1.0034 (0.9933–1.0138) |
| All four searches | Median | Faster · 1.0694 (1.0459–1.0808) | 0.9998 (0.9960–1.0063) | 1.0033 (0.9885–1.0180) |

### Elapsed ratios

| Search | Estimate | AVX2 ÷ AVX-512 | AVX2 repeat | AVX-512 repeat |
|---|---|---:|---:|---:|
| Equal · likelihood | Totals | Inconclusive · 1.0079 (0.9889–1.0253) | 0.9909 (0.9839–0.9986) | 0.9955 (0.9778–1.0088) |
| Equal · likelihood | Median | Inconclusive · 1.0192 (0.9864–1.0296) | 0.9904 (0.9815–1.0024) | 0.9994 (0.9705–1.0116) |
| Equal · depth SNR | Totals | Faster · 1.0540 (1.0441–1.0687) | 1.0055 (0.9943–1.0145) | 1.0002 (0.9921–1.0073) |
| Equal · depth SNR | Median | Faster · 1.0515 (1.0418–1.0755) | 1.0086 (0.9914–1.0167) | 0.9988 (0.9877–1.0113) |
| Errors · likelihood | Totals | Faster · 1.0836 (1.0640–1.1078) | 1.0067 (0.9974–1.0201) | 1.0163 (0.9983–1.0362) |
| Errors · likelihood | Median | Withheld | 0.9993 (0.9964–1.0220) | 1.0135 (0.9882–1.0521) |
| Errors · depth SNR | Totals | Faster · 1.1019 (1.0810–1.1220) | 0.9996 (0.9950–1.0051) | 1.0011 (0.9918–1.0133) |
| Errors · depth SNR | Median | Faster · 1.1114 (1.0762–1.1274) | 0.9993 (0.9930–1.0062) | 0.9972 (0.9890–1.0180) |
| All four searches | Totals | Faster · 1.0628 (1.0492–1.0765) | 1.0009 (0.9971–1.0060) | 1.0034 (0.9933–1.0139) |
| All four searches | Median | Faster · 1.0693 (1.0459–1.0809) | 0.9998 (0.9960–1.0063) | 1.0034 (0.9884–1.0180) |

## Job 4 · AMD EPYC 9V74 80-Core Processor

6 systems · 96 visits

| Search | CPU min | Elapsed min | Peak MiB |
|---|---:|---:|---:|
| Equal · likelihood | 3.347 / 3.370 / 3.279 / 3.325 | 3.348 / 3.371 / 3.280 / 3.326 | 1062.8 / 1061.8 / 1062.8 / 1061.8 |
| Equal · depth SNR | 3.632 / 3.616 / 3.408 / 3.359 | 3.633 / 3.617 / 3.409 / 3.360 | 1062.4 / 1062.3 / 1062.3 / 1062.5 |
| Errors · likelihood | 4.729 / 4.738 / 4.248 / 4.228 | 4.730 / 4.739 / 4.249 / 4.229 | 1062.4 / 1061.7 / 1062.7 / 1061.8 |
| Errors · depth SNR | 4.999 / 5.005 / 4.629 / 4.678 | 5.000 / 5.006 / 4.629 / 4.679 | 1062.9 / 1061.7 / 1062.8 / 1061.8 |
| All four searches | 16.708 / 16.730 / 15.564 / 15.590 | 16.711 / 16.733 / 15.567 / 15.594 | 1062.9 / 1062.3 / 1062.8 / 1062.5 |

### CPU ratios

| Search | Estimate | AVX2 ÷ AVX-512 | AVX2 repeat | AVX-512 repeat |
|---|---|---:|---:|---:|
| Equal · likelihood | Totals | Inconclusive · 1.0207 (1.0055–1.0334) | 0.9931 (0.9821–1.0035) | 0.9863 (0.9647–1.0055) |
| Equal · likelihood | Median | Inconclusive · 1.0263 (0.9994–1.0379) | 0.9957 (0.9799–1.0077) | 0.9941 (0.9611–1.0120) |
| Equal · depth SNR | Totals | Faster · 1.0658 (1.0583–1.0797) | 1.0046 (0.9967–1.0114) | 1.0145 (1.0062–1.0224) |
| Equal · depth SNR | Median | Faster · 1.0608 (1.0571–1.0841) | 1.0069 (0.9941–1.0122) | 1.0166 (1.0007–1.0252) |
| Errors · likelihood | Totals | Faster · 1.1134 (1.0997–1.1289) | 0.9981 (0.9924–1.0046) | 1.0047 (0.9971–1.0157) |
| Errors · likelihood | Median | Faster · 1.1098 (1.0936–1.1384) | 0.9963 (0.9907–1.0055) | 1.0025 (0.9951–1.0209) |
| Errors · depth SNR | Totals | Faster · 1.0800 (1.0605–1.1020) | 0.9987 (0.9906–1.0053) | 0.9894 (0.9736–0.9986) |
| Errors · depth SNR | Median | Faster · 1.0970 (1.0588–1.1047) | 1.0030 (0.9856–1.0066) | 0.9955 (0.9736–1.0000) |
| All four searches | Totals | Faster · 1.0735 (1.0650–1.0859) | 0.9987 (0.9958–1.0015) | 0.9983 (0.9874–1.0059) |
| All four searches | Median | Faster · 1.0720 (1.0625–1.0915) | 0.9988 (0.9944–1.0025) | 1.0033 (0.9866–1.0073) |

### Elapsed ratios

| Search | Estimate | AVX2 ÷ AVX-512 | AVX2 repeat | AVX-512 repeat |
|---|---|---:|---:|---:|
| Equal · likelihood | Totals | Inconclusive · 1.0207 (1.0054–1.0334) | 0.9931 (0.9821–1.0034) | 0.9863 (0.9647–1.0054) |
| Equal · likelihood | Median | Inconclusive · 1.0264 (0.9994–1.0379) | 0.9957 (0.9799–1.0075) | 0.9940 (0.9611–1.0119) |
| Equal · depth SNR | Totals | Faster · 1.0658 (1.0583–1.0796) | 1.0045 (0.9968–1.0113) | 1.0146 (1.0063–1.0224) |
| Equal · depth SNR | Median | Faster · 1.0606 (1.0573–1.0841) | 1.0069 (0.9942–1.0120) | 1.0166 (1.0008–1.0252) |
| Errors · likelihood | Totals | Faster · 1.1133 (1.0996–1.1289) | 0.9981 (0.9924–1.0046) | 1.0047 (0.9971–1.0157) |
| Errors · likelihood | Median | Faster · 1.1098 (1.0936–1.1384) | 0.9962 (0.9907–1.0055) | 1.0025 (0.9951–1.0208) |
| Errors · depth SNR | Totals | Faster · 1.0800 (1.0605–1.1020) | 0.9987 (0.9906–1.0052) | 0.9893 (0.9735–0.9986) |
| Errors · depth SNR | Median | Faster · 1.0969 (1.0588–1.1047) | 1.0029 (0.9856–1.0065) | 0.9954 (0.9735–1.0000) |
| All four searches | Totals | Faster · 1.0735 (1.0650–1.0859) | 0.9987 (0.9957–1.0015) | 0.9983 (0.9874–1.0059) |
| All four searches | Median | Faster · 1.0720 (1.0625–1.0916) | 0.9988 (0.9944–1.0024) | 1.0033 (0.9866–1.0072) |

## Which settings qualify for a dispatch check?

| Search | Combined CPU ratio of totals | Next test |
|---|---:|---|
| Equal · likelihood | Inconclusive · 0.9991 (0.9923–1.0065) | Hold |
| Equal · depth SNR | Inconclusive · 1.0377 (1.0295–1.0454) | Hold |
| Errors · likelihood | Faster · 1.0945 (1.0867–1.1025) | Eligible |
| Errors · depth SNR | Faster · 1.0778 (1.0689–1.0865) | Eligible |

A qualifying setting still requires a dispatch test on supported hardware.
Search settings are scientific choices. The implementation should never
change the objective, the weights or the width rule to reach a speed target.
