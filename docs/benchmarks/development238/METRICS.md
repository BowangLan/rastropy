# Fermi LAT and ZTF table stacking

Times are medians in seconds, followed by ratios of medians and
95% percentile intervals from 10,000 paired resamples of six rounds.
A/A compares identical Astropy calls. The [design](design.md) describes
the controls and decision rule. The pipeline includes FITS reading and
event selection. Other cases start from prepared run tables.

| Operation | Rows | Astropy | Control | Rastropy | Ratio | Interval | A/A | A/A interval | Outcome |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Numeric | 100,000 | 0.002324 | 0.002415 | 0.002324 | 1.000× | 0.873–1.352 | 0.962 | 0.861–1.163 | inconclusive |
| Time | 100,000 | 0.007805 | 0.008380 | 0.001908 | 4.091× | 3.234–4.395 | 0.931 | 0.665–1.037 | inconclusive |
| Gammapy | 100,000 | 0.010860 | 0.009854 | 0.004606 | 2.358× | 2.271–2.482 | 1.102 | 1.007–1.265 | inconclusive |
| Pipeline | 100,000 | 0.082057 | 0.080349 | 0.079359 | 1.034× | 0.955–1.173 | 1.021 | 0.817–1.160 | inconclusive |
| Numeric | 1,000,000 | 0.033421 | 0.039701 | 0.033037 | 1.012× | 0.822–1.854 | 0.842 | 0.289–1.751 | inconclusive |
| Time | 1,000,000 | 0.059959 | 0.058112 | 0.007703 | 7.784× | 2.511–10.452 | 1.032 | 0.919–1.083 | faster |
| Gammapy | 1,000,000 | 0.077332 | 0.079851 | 0.020789 | 3.720× | 3.314–5.001 | 0.968 | 0.686–1.144 | faster |
| Pipeline | 1,000,000 | 0.692594 | 0.681929 | 0.549693 | 1.260× | 1.017–1.399 | 1.016 | 0.840–1.174 | faster |
| Numeric | 3,776,789 | 0.057260 | 0.058260 | 0.098987 | 0.578× | 0.395–0.616 | 0.983 | 0.872–1.034 | slower |
| Time | 3,776,789 | 0.309490 | 0.303178 | 0.035226 | 8.786× | 6.024–20.646 | 1.021 | 0.921–1.416 | faster |
| Gammapy | 3,776,789 | 0.489877 | 0.556023 | 0.069103 | 7.089× | 5.229–9.797 | 0.881 | 0.629–1.233 | inconclusive |
| Pipeline | 3,776,789 | 3.389020 | 3.044041 | 2.585405 | 1.311× | 1.196–1.449 | 1.113 | 1.029–1.299 | inconclusive |
| ZTF (1,024 tables) | 17,521 | 0.112677 | 0.121580 | 0.049021 | 2.299× | 2.082–2.623 | 0.927 | 0.839–1.005 | inconclusive |
| ZTF (8,192 tables) | 144,957 | 1.077280 | 1.078202 | 0.430783 | 2.501× | 1.483–3.008 | 0.999 | 0.825–1.234 | faster |
| ZTF (879 tables) | 18,700,759 | 1.679712 | 1.735139 | 1.476710 | 1.137× | 0.956–1.445 | 0.968 | 0.818–1.132 | inconclusive |

## CPU time and memory

Process CPU medians are in seconds. Peak RSS in MiB includes all
preceding cases, checks and roles. It cannot establish a memory
advantage. The 100× screen requires a lower bound of 100× and the
whole control interval within ±5% of one.

| Operation | Rows | Astropy | Control | Rastropy | Peak RSS | Stable control | 100× screen |
|---|---:|---:|---:|---:|---:|---|---|
| Numeric | 100,000 | 0.002334 | 0.002424 | 0.002251 | 201.0 | False | False |
| Time | 100,000 | 0.007816 | 0.008390 | 0.001920 | 210.9 | False | False |
| Gammapy | 100,000 | 0.010870 | 0.009864 | 0.004615 | 212.6 | False | False |
| Pipeline | 100,000 | 0.081925 | 0.080313 | 0.079369 | 212.6 | False | False |
| Numeric | 1,000,000 | 0.033340 | 0.035995 | 0.033047 | 324.5 | False | False |
| Time | 1,000,000 | 0.059847 | 0.058123 | 0.007713 | 423.6 | False | False |
| Gammapy | 1,000,000 | 0.077345 | 0.079846 | 0.020802 | 438.9 | False | False |
| Pipeline | 1,000,000 | 0.685205 | 0.681756 | 0.549434 | 438.9 | False | False |
| Numeric | 3,776,789 | 0.057216 | 0.057843 | 0.099000 | 719.8 | False | False |
| Time | 3,776,789 | 0.300269 | 0.303069 | 0.028453 | 1075.9 | False | False |
| Gammapy | 3,776,789 | 0.454553 | 0.488230 | 0.069041 | 1133.6 | False | False |
| Pipeline | 3,776,789 | 3.212018 | 3.042994 | 2.584721 | 1133.6 | False | False |
| ZTF (1,024 tables) | 17,521 | 0.112679 | 0.121537 | 0.049016 | 143.7 | False | False |
| ZTF (8,192 tables) | 144,957 | 1.071772 | 1.077706 | 0.419914 | 186.4 | False | False |
| ZTF (879 tables) | 18,700,759 | 1.674948 | 1.730190 | 1.473633 | 1243.8 | False | False |

## Initial build

These earlier exploratory measurements preceded a change to the
public callable's module for serialization. They are an independent
run of the same numerical code. No pooling or selection by timing.

| Operation | Rows | Astropy | Control | Rastropy | Ratio | Interval | A/A | A/A interval | Outcome |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Numeric | 100,000 | 0.002169 | 0.002243 | 0.002104 | 1.031× | 0.559–1.599 | 0.967 | 0.567–1.002 | inconclusive |
| Time | 100,000 | 0.007507 | 0.007490 | 0.001726 | 4.350× | 4.035–5.160 | 1.002 | 0.643–1.120 | faster |
| Gammapy | 100,000 | 0.006843 | 0.007692 | 0.004278 | 1.600× | 0.814–1.900 | 0.890 | 0.843–0.983 | inconclusive |
| Pipeline | 100,000 | 0.089255 | 0.080914 | 0.075663 | 1.180× | 1.100–1.527 | 1.103 | 0.982–1.326 | inconclusive |
| Numeric | 1,000,000 | 0.032986 | 0.033574 | 0.032147 | 1.026× | 0.934–1.428 | 0.982 | 0.840–1.453 | inconclusive |
| Time | 1,000,000 | 0.079455 | 0.070743 | 0.006816 | 11.657× | 8.246–14.643 | 1.123 | 0.717–1.270 | inconclusive |
| Gammapy | 1,000,000 | 0.127756 | 0.153466 | 0.019747 | 6.470× | 4.497–10.812 | 0.832 | 0.621–1.477 | inconclusive |
| Pipeline | 1,000,000 | 0.763247 | 0.788119 | 0.590621 | 1.292× | 1.175–1.427 | 0.968 | 0.899–1.215 | faster |
| Numeric | 3,776,789 | 0.103927 | 0.093493 | 0.126251 | 0.823× | 0.429–1.994 | 1.112 | 0.472–2.426 | inconclusive |
| Time | 3,776,789 | 0.356961 | 0.309637 | 0.025395 | 14.056× | 7.961–18.602 | 1.153 | 0.863–1.701 | inconclusive |
| Gammapy | 3,776,789 | 0.439715 | 0.414073 | 0.063975 | 6.873× | 4.560–7.710 | 1.062 | 0.918–1.294 | inconclusive |
| Pipeline | 3,776,789 | 2.840026 | 3.027303 | 2.552842 | 1.112× | 0.948–1.570 | 0.938 | 0.872–1.169 | inconclusive |
| ZTF (1,024 tables) | 17,521 | 0.120498 | 0.129531 | 0.049395 | 2.439× | 1.754–4.200 | 0.930 | 0.834–1.522 | inconclusive |
| ZTF (8,192 tables) | 144,957 | 1.007736 | 0.974180 | 0.453097 | 2.224× | 1.636–3.743 | 1.034 | 0.880–1.846 | faster |
| ZTF (879 tables) | 18,700,759 | 1.509444 | 1.550539 | 1.743534 | 0.866× | 0.711–1.364 | 0.973 | 0.904–1.341 | inconclusive |
