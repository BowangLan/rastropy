# Fermi LAT measurement estimates

The table shows median wall times in seconds and ratios of medians.
The first twelve rows use six rounds. The last three show a separate
[18-round confirmation](confirmation.md). Both use 10,000 paired bootstrap
resamples for each 95% interval. See the [design](design.md). A/A compares
identical calls. Numbers in parentheses give the rounds per selection.

| Task | Events | Astropy | Control | Rastropy | Ratio | Interval | A/A | A/A interval | Outcome |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Add mission time | 100,000 | 0.023768 | 0.024312 | 0.009671 | 2.458× | 1.791–2.650 | 0.978 | 0.874–1.033 | faster |
| TT to UTC | 100,000 | 0.053993 | 0.056954 | 0.002962 | 18.227× | 11.511–22.475 | 0.948 | 0.908–1.041 | inconclusive |
| UTC to TAI | 100,000 | 0.015839 | 0.017412 | 0.001780 | 8.897× | 7.416–10.445 | 0.910 | 0.852–1.047 | inconclusive |
| Selection (6) | 100,000 | 0.121089 | 0.117067 | 0.055774 | 2.171× | 1.806–2.364 | 1.034 | 0.946–1.094 | faster |
| Add mission time | 1,000,000 | 0.485065 | 0.573651 | 0.152257 | 3.186× | 1.992–4.201 | 0.846 | 0.645–1.300 | inconclusive |
| TT to UTC | 1,000,000 | 0.554664 | 0.576557 | 0.022544 | 24.604× | 23.208–27.915 | 0.962 | 0.811–1.076 | faster |
| UTC to TAI | 1,000,000 | 0.207051 | 0.205752 | 0.011761 | 17.605× | 16.797–19.215 | 1.006 | 0.970–1.081 | faster |
| Selection (6) | 1,000,000 | 1.134103 | 1.126657 | 0.412032 | 2.752× | 2.440–2.912 | 1.007 | 0.894–1.114 | faster |
| Add mission time | 3,776,789 | 1.778658 | 1.771794 | 0.517177 | 3.439× | 3.252–3.878 | 1.004 | 0.955–1.079 | faster |
| TT to UTC | 3,776,789 | 2.143415 | 2.224039 | 0.088845 | 24.125× | 19.717–41.036 | 0.964 | 0.920–1.657 | faster |
| UTC to TAI | 3,776,789 | 0.809715 | 0.787669 | 0.040727 | 19.881× | 19.239–23.283 | 1.028 | 0.980–1.110 | faster |
| Selection (6) | 3,776,789 | 4.563997 | 4.496956 | 1.403645 | 3.252× | 2.877–3.640 | 1.015 | 0.927–1.156 | faster |
| Selection (18) | 100,000 | 0.098253 | 0.101498 | 0.048268 | 2.036× | 1.847–2.334 | 0.968 | 0.888–1.101 | faster |
| Selection (18) | 1,000,000 | 1.086264 | 1.093117 | 0.308751 | 3.518× | 3.284–3.684 | 0.994 | 0.952–1.018 | faster |
| Selection (18) | 3,776,789 | 4.420698 | 4.349430 | 1.440409 | 3.069× | 2.900–3.240 | 1.016 | 0.960–1.065 | faster |

## Process CPU time and memory

Process CPU medians are in seconds. The RSS high-water mark in MiB
covers all roles and earlier cases in the same process. It cannot
establish a memory advantage for one implementation. The studies ran
in separate processes.

| Task | Selected | Astropy | Control | Rastropy | Peak RSS | Stable A/A | 100× screen |
|---|---:|---:|---:|---:|---:|---|---|
| Add mission time | all | 0.023321 | 0.023592 | 0.009663 | 201.1 | False | False |
| TT to UTC | all | 0.053953 | 0.057023 | 0.002981 | 201.1 | False | False |
| UTC to TAI | all | 0.015858 | 0.017423 | 0.001790 | 201.1 | False | False |
| Selection (6) | 15,422 | 0.121069 | 0.117075 | 0.055756 | 210.6 | False | False |
| Add mission time | all | 0.473181 | 0.573443 | 0.150481 | 325.7 | False | False |
| TT to UTC | all | 0.551929 | 0.576253 | 0.022554 | 325.7 | False | False |
| UTC to TAI | all | 0.207004 | 0.205739 | 0.011772 | 325.8 | False | False |
| Selection (6) | 15,422 | 1.108325 | 1.124906 | 0.411461 | 419.3 | False | False |
| Add mission time | all | 1.777201 | 1.770596 | 0.516853 | 707.1 | False | False |
| TT to UTC | all | 2.112510 | 2.209265 | 0.077615 | 707.1 | False | False |
| UTC to TAI | all | 0.808915 | 0.785403 | 0.040720 | 707.1 | False | False |
| Selection (6) | 15,422 | 4.560146 | 4.347407 | 1.403062 | 1060.1 | False | False |
| Selection (18) | 15,422 | 0.098228 | 0.101372 | 0.048276 | 1062.1 | False | False |
| Selection (18) | 15,422 | 1.085890 | 1.092795 | 0.305750 | 1062.1 | True | False |
| Selection (18) | 15,422 | 4.418095 | 4.316454 | 1.439733 | 1062.1 | False | False |
