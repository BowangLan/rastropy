# DESI measurement estimates

The table shows median wall times in seconds and ratios of medians.
Intervals use 10,000 paired bootstrap resamples of the six balanced
rounds. A/A compares identical Astropy calls. See the [design](design.md).

| Task | Spectra | Astropy | Control | Rastropy | Ratio | Interval | A/A | A/A interval | Outcome |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Flux array | 64 | 0.003701 | 0.003748 | 0.003812 | 0.971× | 0.629–1.099 | 0.987 | 0.769–1.132 | inconclusive |
| Rest frequencies | 64 | 0.001592 | 0.001782 | 0.001920 | 0.829× | 0.705–1.883 | 0.893 | 0.478–2.094 | inconclusive |
| Specutils | 64 | 0.008877 | 0.008691 | 0.009535 | 0.931× | 0.811–1.108 | 1.021 | 0.955–1.156 | inconclusive |
| FITS to Specutils | 64 | 0.751386 | 0.883208 | 0.728765 | 1.031× | 0.915–1.075 | 0.851 | 0.753–1.009 | inconclusive |
| Flux array | 512 | 0.014119 | 0.013715 | 0.013519 | 1.044× | 0.861–1.189 | 1.029 | 0.916–1.178 | inconclusive |
| Rest frequencies | 512 | 0.016256 | 0.015737 | 0.017525 | 0.928× | 0.517–1.110 | 1.033 | 0.445–1.257 | inconclusive |
| Specutils | 512 | 0.050391 | 0.057400 | 0.056575 | 0.891× | 0.567–1.090 | 0.878 | 0.734–1.119 | inconclusive |
| FITS to Specutils | 512 | 1.130873 | 0.962700 | 1.078841 | 1.048× | 0.821–1.209 | 1.175 | 0.852–1.313 | inconclusive |
| Flux array | 3,466 | 0.612603 | 0.693253 | 0.401000 | 1.528× | 1.192–2.126 | 0.884 | 0.744–1.068 | inconclusive |
| Rest frequencies | 2,054 | 0.361959 | 0.360678 | 0.118056 | 3.066× | 2.461–4.539 | 1.004 | 0.864–1.530 | faster |
| Specutils | 3,466 | 2.165926 | 2.112481 | 1.802304 | 1.202× | 1.001–1.865 | 1.025 | 0.888–1.451 | faster |
| FITS to Specutils | 2,054 | 2.402295 | 2.990948 | 2.792994 | 0.860× | 0.710–1.053 | 0.803 | 0.606–0.966 | inconclusive |

## Process CPU time and memory

Process CPU medians are in seconds. The RSS high-water mark in MiB
covers every role and all earlier cases in this process. It cannot
establish a memory advantage for an individual implementation.

| Task | Pixels | Astropy | Control | Rastropy | Peak RSS | Stable A/A | 100× screen |
|---|---:|---:|---:|---:|---:|---|---|
| Flux array | 497,984 | 0.003745 | 0.003666 | 0.003823 | 503.4 | False | False |
| Rest frequencies | 497,984 | 0.001604 | 0.001797 | 0.001931 | 537.0 | False | False |
| Specutils | 497,984 | 0.008889 | 0.008703 | 0.009546 | 537.0 | False | False |
| FITS to Specutils | 497,984 | 0.750137 | 0.777019 | 0.721319 | 537.2 | False | False |
| Flux array | 3,983,872 | 0.014129 | 0.013726 | 0.013531 | 546.1 | False | False |
| Rest frequencies | 3,983,872 | 0.015842 | 0.015055 | 0.017487 | 612.6 | False | False |
| Specutils | 3,983,872 | 0.050343 | 0.057413 | 0.056586 | 612.6 | False | False |
| FITS to Specutils | 3,983,872 | 1.112005 | 0.924736 | 1.042469 | 612.6 | False | False |
| Flux array | 26,968,946 | 0.612404 | 0.692850 | 0.400919 | 1036.7 | False | False |
| Rest frequencies | 15,982,174 | 0.350157 | 0.314153 | 0.115434 | 1051.8 | False | False |
| Specutils | 26,968,946 | 2.112968 | 2.090771 | 1.754623 | 1228.4 | False | False |
| FITS to Specutils | 15,982,174 | 2.401447 | 2.779511 | 2.788608 | 1228.4 | False | False |
