# Fermi LAT and ZTF table stacking

Times are medians in seconds, followed by ratios of medians and
95% percentile intervals from 10,000 paired resamples of six rounds.
A/A compares identical Astropy calls. The [design](design.md) describes
the controls and decision rule. The pipeline includes FITS reading and
event selection. Other cases start from prepared run tables.

## Lower contention repeat

The [repeat](repeat.md) used a fresh installation after the project
build and tests ended. See the original run and previous wheel below.

| Operation | Rows | Astropy | Control | Rastropy | Ratio | Interval | A/A | A/A interval | Outcome |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Numeric | 100,000 | 0.002208 | 0.002242 | 0.001786 | 1.236× | 0.573–1.442 | 0.985 | 0.904–1.289 | inconclusive |
| Time | 100,000 | 0.007117 | 0.007554 | 0.001977 | 3.600× | 1.459–4.292 | 0.942 | 0.582–1.060 | inconclusive |
| Gammapy | 100,000 | 0.007969 | 0.007360 | 0.004255 | 1.873× | 1.513–2.383 | 1.083 | 0.883–1.410 | inconclusive |
| Pipeline | 100,000 | 0.075330 | 0.080476 | 0.074105 | 1.017× | 0.905–1.085 | 0.936 | 0.762–0.965 | inconclusive |
| Numeric | 1,000,000 | 0.038350 | 0.031431 | 0.025006 | 1.534× | 0.823–2.510 | 1.220 | 1.006–1.866 | inconclusive |
| Time | 1,000,000 | 0.073834 | 0.072947 | 0.023664 | 3.120× | 2.594–4.577 | 1.012 | 0.864–1.065 | faster |
| Gammapy | 1,000,000 | 0.079933 | 0.068155 | 0.016398 | 4.875× | 2.966–6.711 | 1.173 | 0.791–1.629 | inconclusive |
| Pipeline | 1,000,000 | 0.701371 | 0.738673 | 0.631218 | 1.111× | 0.888–1.504 | 0.950 | 0.660–1.245 | inconclusive |
| Numeric | 3,776,789 | 0.065240 | 0.064243 | 0.040392 | 1.615× | 1.010–1.993 | 1.016 | 0.499–1.198 | faster |
| Time | 3,776,789 | 0.374415 | 0.342517 | 0.024255 | 15.437× | 11.684–23.020 | 1.093 | 0.717–1.605 | inconclusive |
| Gammapy | 3,776,789 | 0.396471 | 0.416906 | 0.069735 | 5.685× | 5.484–6.810 | 0.951 | 0.623–1.158 | faster |
| Pipeline | 3,776,789 | 3.012701 | 3.437819 | 2.780276 | 1.084× | 0.938–1.204 | 0.876 | 0.814–1.005 | inconclusive |
| ZTF (1,024 tables) | 17,521 | 0.116299 | 0.107366 | 0.048064 | 2.420× | 2.116–2.427 | 1.083 | 0.936–1.153 | inconclusive |
| ZTF (8,192 tables) | 144,957 | 1.014938 | 1.025931 | 0.451788 | 2.246× | 1.353–2.698 | 0.989 | 0.882–1.127 | faster |
| ZTF (879 tables) | 18,700,759 | 1.689043 | 1.560316 | 0.802360 | 2.105× | 1.924–2.490 | 1.083 | 0.808–1.254 | inconclusive |

## CPU time and memory

Process CPU medians are in seconds. Peak RSS in MiB includes all
preceding cases, checks and roles. It cannot establish a memory
advantage. The 100× screen requires a lower bound of 100× and the
whole control interval within ±5% of one.

| Operation | Rows | Astropy | Control | Rastropy | Peak RSS | Stable control | 100× screen |
|---|---:|---:|---:|---:|---:|---|---|
| Numeric | 100,000 | 0.002218 | 0.002251 | 0.001800 | 201.6 | False | False |
| Time | 100,000 | 0.007129 | 0.007503 | 0.001986 | 211.9 | False | False |
| Gammapy | 100,000 | 0.007736 | 0.007369 | 0.004265 | 213.7 | False | False |
| Pipeline | 100,000 | 0.075338 | 0.080448 | 0.074104 | 213.7 | False | False |
| Numeric | 1,000,000 | 0.038415 | 0.031442 | 0.025003 | 327.8 | False | False |
| Time | 1,000,000 | 0.073844 | 0.072524 | 0.022826 | 419.3 | False | False |
| Gammapy | 1,000,000 | 0.079928 | 0.068153 | 0.016408 | 434.6 | False | False |
| Pipeline | 1,000,000 | 0.699737 | 0.738456 | 0.630871 | 434.6 | False | False |
| Numeric | 3,776,789 | 0.065251 | 0.064254 | 0.040386 | 732.4 | False | False |
| Time | 3,776,789 | 0.373832 | 0.328032 | 0.024252 | 1079.3 | False | False |
| Gammapy | 3,776,789 | 0.396091 | 0.416518 | 0.067930 | 1136.9 | False | False |
| Pipeline | 3,776,789 | 3.006993 | 3.424344 | 2.766716 | 1136.9 | False | False |
| ZTF (1,024 tables) | 17,521 | 0.116312 | 0.107356 | 0.048063 | 144.5 | False | False |
| ZTF (8,192 tables) | 144,957 | 0.997354 | 1.023520 | 0.451513 | 187.1 | False | False |
| ZTF (879 tables) | 18,700,759 | 1.687797 | 1.559078 | 0.802150 | 1241.3 | False | False |

## Direct wheel comparison

The [24 balanced rounds](paired.md) cover the full numeric stack.
Each interpreter ran both the candidate and the stock reference.

| Numerator | Denominator | Medians in ms | Ratio | 95% interval |
|---|---|---:|---:|---:|
| previous rastropy | current rastropy | 108.07 / 73.96 | 1.461× | 1.255–1.782 |
| previous astropy | previous rastropy | 109.20 / 108.07 | 1.010× | 0.845–1.110 |
| current astropy | current rastropy | 119.87 / 73.96 | 1.621× | 1.300–1.991 |
| previous astropy | current astropy | 109.20 / 119.87 | 0.911× | 0.774–1.076 |

## Original run with overlapping build and tests

| Operation | Rows | Astropy | Control | Rastropy | Ratio | Interval | A/A | A/A interval | Outcome |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Numeric | 100,000 | 0.002268 | 0.002106 | 0.001639 | 1.384× | 1.125–1.477 | 1.077 | 0.932–1.243 | inconclusive |
| Time | 100,000 | 0.007318 | 0.007849 | 0.001862 | 3.930× | 3.784–4.402 | 0.932 | 0.751–1.056 | inconclusive |
| Gammapy | 100,000 | 0.007742 | 0.006728 | 0.004229 | 1.831× | 1.260–8.341 | 1.151 | 1.018–5.886 | inconclusive |
| Pipeline | 100,000 | 0.076983 | 0.101966 | 0.068518 | 1.124× | 0.618–2.090 | 0.755 | 0.388–1.676 | inconclusive |
| Numeric | 1,000,000 | 0.031324 | 0.036968 | 0.024037 | 1.303× | 0.819–1.593 | 0.847 | 0.629–0.968 | inconclusive |
| Time | 1,000,000 | 0.068222 | 0.073811 | 0.018731 | 3.642× | 3.137–4.310 | 0.924 | 0.687–1.253 | inconclusive |
| Gammapy | 1,000,000 | 0.095157 | 0.078193 | 0.020090 | 4.737× | 1.409–8.323 | 1.217 | 1.065–1.800 | inconclusive |
| Pipeline | 1,000,000 | 0.706216 | 0.598725 | 0.553515 | 1.276× | 1.040–1.521 | 1.180 | 1.016–1.383 | inconclusive |
| Numeric | 3,776,789 | 0.069726 | 0.082054 | 0.036684 | 1.901× | 1.690–2.295 | 0.850 | 0.655–1.003 | inconclusive |
| Time | 3,776,789 | 0.355765 | 0.325276 | 0.023673 | 15.029× | 12.689–23.201 | 1.094 | 0.666–1.739 | inconclusive |
| Gammapy | 3,776,789 | 0.489734 | 0.604794 | 0.097988 | 4.998× | 2.857–8.279 | 0.810 | 0.500–1.301 | inconclusive |
| Pipeline | 3,776,789 | 3.879489 | 4.183762 | 3.089184 | 1.256× | 0.956–1.472 | 0.927 | 0.858–1.125 | inconclusive |
| ZTF (1,024 tables) | 17,521 | 0.114078 | 0.114726 | 0.049541 | 2.303× | 2.157–2.451 | 0.994 | 0.841–1.081 | faster |
| ZTF (8,192 tables) | 144,957 | 0.961916 | 0.982550 | 0.407062 | 2.363× | 2.093–2.627 | 0.979 | 0.863–1.076 | faster |
| ZTF (879 tables) | 18,700,759 | 1.783778 | 1.764596 | 0.785247 | 2.272× | 1.852–2.774 | 1.011 | 0.704–1.250 | faster |

## Previous wheel

These [earlier measurements](../development238/REPORT.md) used
the previous adapter and Rust implementation. They have separate
control trials. Use the direct wheel comparison for the regression.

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
