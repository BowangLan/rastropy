# Catalog timing estimates

The first three cases use the default missing-value convention. The fourth
writes separate mask columns. The final case reads the file immediately
after writing with the default convention. All times are in seconds.
Intervals are paired 95% bootstrap estimates. Each row uses six rounds.

| Case | Astropy | Second Astropy | Rastropy | Speed ratio | Interval | A/A | A/A interval |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 131,072 rows | 6.36425 | 6.53863 | 0.02643 | 240.79× | 210.554–261.222 | 0.973 | 0.874–1.016 |
| 524,288 rows | 27.38311 | 27.32125 | 0.11362 | 241.00× | 203.168–266.186 | 1.002 | 0.952–1.053 |
| 2,475,295 rows | 141.32927 | 143.45132 | 1.05333 | 134.17× | 88.781–152.628 | 0.985 | 0.952–1.016 |
| Data + mask, 131,072 | 1.43887 | 1.62417 | 0.03927 | 36.64× | 22.753–39.184 | 0.886 | 0.710–1.014 |
| Write and read, 131,072 | 7.57310 | 7.85676 | 0.55403 | 13.67× | 11.367–15.004 | 0.964 | 0.808–1.074 |

## CPU times and memory

High-water RSS includes all three roles and setup in each process.
It cannot establish a memory reduction for either writer.

| Case | Astropy CPU | Second Astropy CPU | Rastropy CPU | Max RSS, MiB | Exploratory result | Stable A/A interval |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| 131,072 rows | 6.31444 | 6.42649 | 0.02644 | 131.6 | faster | no |
| 524,288 rows | 26.87538 | 27.15114 | 0.11054 | 304.0 | faster | no |
| 2,475,295 rows | 130.69230 | 130.30024 | 1.02123 | 1173.3 | faster | yes |
| Data + mask, 131,072 | 1.31872 | 1.40049 | 0.03336 | 354.7 | inconclusive | no |
| Write and read, 131,072 | 6.93047 | 7.24798 | 0.54206 | 224.4 | faster | no |
