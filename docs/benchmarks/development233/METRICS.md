# Time to produce a target list

Wall and process CPU times are medians in seconds. Speed is the ratio
of baseline to scoped medians. Intervals are 95% paired bootstrap
estimates using the [prespecified design](design.md).

## All rows

Each comparison used four alternating pairs. The Astropy columns
baseline formats each coordinate array separately and joins labels
in Python. It was measured in its own pairs after the SkyCoord pairs.
The reference control for identical code was omitted here, so
these comparisons are descriptive regardless of the ratios.

| Input | Astropy baseline | Baseline | Rastropy | Speed | Interval | Baseline CPU | Rastropy CPU |
|---|---|---:|---:|---:|---:|---:|---:|
| ZTF · 131,072 | SkyCoord | 28.07682 | 0.08144 | 344.78× | 248.699–438.811 | 26.31598 | 0.07004 |
| ZTF · 131,072 | Columns | 8.30911 | 0.06329 | 131.29× | 127.689–160.434 | 7.71504 | 0.06263 |
| SDSS · 546,856 | SkyCoord | 119.50060 | 0.39191 | 304.92× | 242.159–378.525 | 112.40513 | 0.38754 |
| SDSS · 546,856 | Columns | 33.90846 | 0.43884 | 77.27× | 62.223–100.853 | 32.10781 | 0.42099 |
| ZTF · 899,259 | SkyCoord | 198.32039 | 0.57407 | 345.46× | 259.310–465.711 | 185.83671 | 0.46129 |
| ZTF · 899,259 | Columns | 50.82898 | 0.46773 | 108.67× | 97.929–122.600 | 50.75210 | 0.46298 |

## Selected targets

Six rounds cover all permutations of two identical Astropy calls
and one scoped call. A/A is the first Astropy median divided by the
second. Each control interval extends outside [0.95, 1.05]. No
selected case passes the combined stability and 100× screen.

| Input | Selected | Astropy | Control | Rastropy | Speed | Interval | A/A | A/A interval | Exploratory result |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ZTF · 131,072 | 2,101 | 0.60195 | 0.49909 | 0.03753 | 16.04× | 12.277–21.244 | 1.2061 | 1.018–2.003 | inconclusive |
| SDSS · 546,856 | 28,621 | 6.14782 | 6.09008 | 0.11351 | 54.16× | 36.215–71.736 | 1.0095 | 0.946–1.083 | faster |
| ZTF · 899,259 | 38,153 | 9.99549 | 10.22583 | 1.64567 | 6.07× | 4.715–6.324 | 0.9775 | 0.911–1.129 | faster |

## Selected CPU times and process memory

RSS in MiB is the high-water mark of the process for that comparison.
It includes setup and all implementations. It cannot isolate the
memory use of either library.

| Input | Astropy CPU | Control CPU | Rastropy CPU | Selected peak RSS | All rows peak RSS |
|---|---:|---:|---:|---:|---:|
| ZTF · 131,072 | 0.58406 | 0.48539 | 0.03724 | 133.7 | 154.4 |
| SDSS · 546,856 | 5.86001 | 5.79214 | 0.11074 | 226.1 | 271.7 |
| ZTF · 899,259 | 9.35184 | 9.41742 | 1.52075 | 518.2 | 349.3 |
