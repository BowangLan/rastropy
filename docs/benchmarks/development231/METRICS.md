# Catalog timing estimates

Each pair of survey cases uses the same observations and default missing-value
convention. The final two cases include Specutils spectrum construction after
writing the table. All times are median seconds. A/A compares identical calls.
Intervals are paired 95% bootstrap estimates. Each row uses six rounds.

| Case | Astropy | Second Astropy | Rastropy | Speed ratio | Interval | A/A | A/A interval |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Read, 131,072 rows | 0.56787 | 0.55694 | 0.02191 | 25.92× | 21.099–28.034 | 1.020 | 0.866–1.130 |
| Write + read, 131,072 rows | 7.63798 | 7.46143 | 0.06048 | 126.29× | 81.580–141.378 | 1.024 | 0.893–1.096 |
| Read, 524,288 rows | 2.50476 | 2.59381 | 0.11089 | 22.59× | 14.316–25.839 | 0.966 | 0.712–1.225 |
| Write + read, 524,288 rows | 32.71643 | 32.51578 | 0.33946 | 96.38× | 86.555–112.091 | 1.006 | 0.969–1.189 |
| Read, 2,475,295 rows | 11.98537 | 13.75004 | 0.72222 | 16.60× | 14.277–21.528 | 0.872 | 0.817–1.080 |
| Write + read, 2,475,295 rows | 142.11366 | 149.88944 | 2.09118 | 67.96× | 54.910–75.604 | 0.948 | 0.928–1.023 |
| SDSS, 3,827 pixels | 0.04447 | 0.04388 | 0.04990 | 0.89× | 0.552–0.999 | 1.013 | 0.855–1.086 |
| DESI, 7,746 pixels | 0.10806 | 0.11522 | 0.01916 | 5.64× | 5.031–6.229 | 0.938 | 0.846–0.996 |

## CPU times and memory

High-water RSS includes all three roles and setup in each process.
It cannot establish a memory reduction for an individual implementation.

| Case | Astropy CPU | Second Astropy CPU | Rastropy CPU | Max RSS, MiB | Exploratory result | Stable A/A interval | Clears 100× screen |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- |
| Read, 131,072 rows | 0.53930 | 0.53563 | 0.02069 | 136.7 | faster | no | no |
| Write + read, 131,072 rows | 7.26783 | 7.06849 | 0.05625 | 171.8 | faster | no | no |
| Read, 524,288 rows | 2.35919 | 2.41531 | 0.11064 | 329.5 | faster | no | no |
| Write + read, 524,288 rows | 30.05900 | 29.19071 | 0.31488 | 456.2 | faster | no | no |
| Read, 2,475,295 rows | 11.47428 | 12.29463 | 0.67001 | 1262.6 | inconclusive | no | no |
| Write + read, 2,475,295 rows | 135.35939 | 138.12409 | 1.98615 | 1844.3 | inconclusive | no | no |
| SDSS, 3,827 pixels | 0.04426 | 0.04389 | 0.04846 | 199.0 | slower | no | no |
| DESI, 7,746 pixels | 0.10807 | 0.11161 | 0.01917 | 202.5 | inconclusive | no | no |

## PyArrow and the scoped reader

Each row uses six alternating pairs in a separate process. The ratio divides
PyArrow time by scoped time. Ratios below one favor PyArrow. See the
[report](REPORT.md) for semantics and other engines.

| Input | PyArrow | Scoped Rust | Ratio | 95% interval | PyArrow CPU | Rust CPU |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| medium | 0.03953 | 0.02756 | 1.434× | 1.312–1.617 | 0.03934 | 0.02758 |
| large | 0.14745 | 0.09936 | 1.484× | 1.311–1.750 | 0.14745 | 0.09937 |
| super | 0.63198 | 0.55245 | 1.144× | 1.045–1.315 | 0.62876 | 0.55240 |
