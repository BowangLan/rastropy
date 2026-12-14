# Hale detector FITS timings

Times are medians in seconds, followed by ratios of medians and
95% percentile intervals from 10,000 paired resamples of 12 rounds.
A/A compares identical Astropy calls. The [design](design.md) describes
the controls and decision rule. The instrument produced 8,586,240 pixels per frame.
The header inventory reads only metadata.

| Operation | Frames | Astropy | Control | Rastropy | Ratio | Interval | A/A | A/A interval | Outcome |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Read headers | 1 | 0.001490 | 0.001521 | 0.001635 | 0.911× | 0.788–0.989 | 0.979 | 0.847–1.065 | slower |
| Read pixels | 1 | 0.015228 | 0.015159 | 0.012029 | 1.266× | 1.157–1.392 | 1.005 | 0.955–1.098 | faster |
| Add DATASUM | 1 | 0.020922 | 0.019889 | 0.002820 | 7.418× | 6.621–8.658 | 1.052 | 0.974–1.240 | inconclusive |
| CCD round trip | 1 | 0.227287 | 0.232931 | 0.174582 | 1.302× | 1.168–1.472 | 0.976 | 0.822–1.142 | faster |
| Read headers | 6 | 0.007028 | 0.007381 | 0.006431 | 1.093× | 1.010–1.186 | 0.952 | 0.895–1.102 | inconclusive |
| Read pixels | 6 | 0.168676 | 0.131500 | 0.098729 | 1.708× | 1.128–2.023 | 1.283 | 0.925–1.482 | inconclusive |
| Add DATASUM | 6 | 0.133972 | 0.130977 | 0.016743 | 8.002× | 7.232–9.103 | 1.023 | 0.937–1.130 | faster |
| CCD round trip | 6 | 1.430454 | 1.408280 | 1.146142 | 1.248× | 1.120–1.371 | 1.016 | 0.945–1.080 | faster |
| Read headers | 14 | 0.013915 | 0.016137 | 0.012856 | 1.082× | 0.991–1.237 | 0.862 | 0.522–0.990 | inconclusive |
| Read pixels | 14 | 0.296785 | 0.273746 | 0.220455 | 1.346× | 1.126–1.513 | 1.084 | 0.947–1.273 | inconclusive |
| Add DATASUM | 14 | 1.072015 | 1.034213 | 0.037562 | 28.540× | 26.113–31.283 | 1.037 | 0.911–1.157 | faster |
| CCD round trip | 14 | 4.349975 | 4.204466 | 2.571386 | 1.692× | 1.530–1.912 | 1.035 | 0.985–1.148 | faster |

## CPU time and memory

Process CPU medians are in seconds. Peak RSS in MiB includes all
preceding cases, checks and roles. It cannot establish a memory
advantage. The 100× screen requires a lower bound of 100× and the
whole control interval within ±5% of one.

| Operation | Frames | Astropy | Control | Rastropy | Peak RSS | Stable control | 100× screen |
|---|---:|---:|---:|---:|---:|---|---|
| Read headers | 1 | 0.001498 | 0.001499 | 0.001618 | 83.2 | False | False |
| Read pixels | 1 | 0.015174 | 0.014962 | 0.011729 | 116.3 | False | False |
| Add DATASUM | 1 | 0.020596 | 0.019900 | 0.002813 | 132.8 | False | False |
| CCD round trip | 1 | 0.225090 | 0.230793 | 0.173476 | 166.4 | False | False |
| Read headers | 6 | 0.007037 | 0.007390 | 0.006441 | 166.4 | False | False |
| Read pixels | 6 | 0.164013 | 0.128004 | 0.098746 | 199.2 | False | False |
| Add DATASUM | 6 | 0.133911 | 0.129660 | 0.016753 | 215.6 | False | False |
| CCD round trip | 6 | 1.395272 | 1.361827 | 1.096148 | 330.4 | False | False |
| Read headers | 14 | 0.013924 | 0.015826 | 0.012864 | 330.4 | False | False |
| Read pixels | 14 | 0.290997 | 0.267529 | 0.216693 | 330.4 | False | False |
| Add DATASUM | 14 | 1.057031 | 1.027780 | 0.037574 | 346.8 | False | False |
| CCD round trip | 14 | 4.130981 | 3.910785 | 2.541416 | 592.7 | False | False |
