# Kepler-69 periodogram timings

Times are medians in seconds, followed by ratios of medians and
95% percentile intervals from 10,000 paired resamples of six rounds.
A/A compares identical Astropy calls. The [design](design.md) describes
the controls and decision rule. Lightkurve includes FITS reading and
stitching. Prepared searches include finding the best period.

| Operation | Samples | Astropy | Control | Rastropy | Ratio | Interval | A/A | A/A interval | Outcome |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1 harmonic | 1,624 | 0.004056 | 0.004162 | 0.003575 | 1.135× | 1.039–1.320 | 0.975 | 0.726–2.654 | faster |
| 2 harmonics | 1,624 | 0.120299 | 0.128577 | 0.008083 | 14.884× | 7.169–17.113 | 0.936 | 0.781–1.038 | inconclusive |
| 4 harmonics | 1,624 | 0.310415 | 0.307262 | 0.014640 | 21.203× | 18.105–23.726 | 1.010 | 0.855–1.135 | faster |
| Lightkurve | 1,624 | 0.245855 | 0.249288 | 0.110556 | 2.224× | 2.062–2.408 | 0.986 | 0.921–1.116 | faster |
| 1 harmonic | 18,422 | 0.042300 | 0.042436 | 0.038655 | 1.094× | 0.889–1.203 | 0.997 | 0.869–1.160 | inconclusive |
| 2 harmonics | 18,422 | 1.639246 | 1.595542 | 0.111502 | 14.702× | 13.783–15.890 | 1.027 | 0.932–1.083 | faster |
| 4 harmonics | 18,422 | 3.600288 | 3.743960 | 0.153243 | 23.494× | 22.357–25.493 | 0.962 | 0.915–1.038 | faster |
| Lightkurve | 18,422 | 2.062700 | 2.177329 | 0.738912 | 2.792× | 2.684–2.924 | 0.947 | 0.893–0.992 | inconclusive |
| 1 harmonic | 64,793 | 0.202909 | 0.241816 | 0.224787 | 0.903× | 0.808–1.229 | 0.839 | 0.665–1.270 | inconclusive |
| 2 harmonics | 64,793 | 5.779114 | 5.843957 | 0.610830 | 9.461× | 7.047–10.297 | 0.989 | 0.933–1.038 | faster |
| 4 harmonics | 64,793 | 13.849257 | 14.006332 | 0.758140 | 18.267× | 12.069–19.140 | 0.989 | 0.925–1.197 | faster |
| Lightkurve | 64,793 | 8.059964 | 8.003926 | 2.820284 | 2.858× | 2.603–3.345 | 1.007 | 0.974–1.089 | faster |

## CPU time and memory

Process CPU medians are in seconds. Peak RSS in MiB includes all
preceding cases, checks and roles. It cannot establish a memory
advantage. The 100× screen requires a lower bound of 100× and the
whole control interval within ±5% of one.

| Operation | Samples | Astropy | Control | Rastropy | Peak RSS | Stable control | 100× screen |
|---|---:|---:|---:|---:|---:|---|---|
| 1 harmonic | 1,624 | 0.004064 | 0.004173 | 0.003585 | 226.0 | False | False |
| 2 harmonics | 1,624 | 0.116805 | 0.123599 | 0.007781 | 226.3 | False | False |
| 4 harmonics | 1,624 | 0.303407 | 0.293147 | 0.014316 | 227.1 | False | False |
| Lightkurve | 1,624 | 0.245759 | 0.249118 | 0.110509 | 230.7 | False | False |
| 1 harmonic | 18,422 | 0.042210 | 0.042384 | 0.038511 | 243.0 | False | False |
| 2 harmonics | 18,422 | 1.601457 | 1.592977 | 0.111436 | 245.9 | False | False |
| 4 harmonics | 18,422 | 3.585219 | 3.660259 | 0.153198 | 253.0 | False | False |
| Lightkurve | 18,422 | 2.061890 | 2.176326 | 0.738780 | 253.0 | False | False |
| 1 harmonic | 64,793 | 0.202855 | 0.232561 | 0.224730 | 296.8 | False | False |
| 2 harmonics | 64,793 | 5.765775 | 5.616200 | 0.610181 | 300.1 | False | False |
| 4 harmonics | 64,793 | 13.683279 | 13.463595 | 0.757831 | 310.1 | False | False |
| Lightkurve | 64,793 | 7.994857 | 7.902381 | 2.789779 | 318.7 | False | False |
