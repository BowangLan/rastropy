# NEOWISE apparent directions

All times are medians in milliseconds. A and B are fresh stock workers. Scope uses the Astropy imports with two accelerators. Local uses Rastropy imports with no scopes. Intervals are 95% paired bootstrap estimates. Only total wall time is eligible for the 100× test.

## File to separation, wall time

| Rows | Method | A | B | Candidate | Ratio and interval | A/B interval | Screen |
|---:|---|---:|---:|---:|---:|---:|---|
| 8,192 | Scope | 1,295.42 | 1,317.33 | 28.47 | 45.50× (44.121–48.952) | 0.925–1.121 | Unstable control |
| 8,192 | Local | 1,295.42 | 1,317.33 | 27.55 | 47.02× (40.891–52.283) | 0.925–1.121 | Unstable control |
| 65,536 | Scope | 10,681.60 | 11,375.92 | 92.87 | 115.02× (102.636–123.141) | 0.898–0.989 | Unstable control |
| 65,536 | Local | 10,681.60 | 11,375.92 | 84.24 | 126.80× (105.043–141.192) | 0.898–0.989 | Unstable control |
| 732,246 | Scope | 124,011.49 | 120,205.71 | 1,276.80 | 97.13× (82.968–117.890) | 0.954–1.062 | Unstable control |
| 732,246 | Local | 124,011.49 | 120,205.71 | 846.79 | 146.45× (123.348–161.500) | 0.954–1.062 | Unstable control |

## Frame transformation only, wall time

| Rows | Method | A | B | Candidate | Ratio and interval | A/B interval | Screen |
|---:|---|---:|---:|---:|---:|---:|---|
| 8,192 | Scope | 549.03 | 588.18 | 5.89 | 93.23× (85.586–105.449) | 0.863–1.055 | Diagnostic |
| 8,192 | Local | 549.03 | 588.18 | 7.84 | 70.05× (65.159–77.924) | 0.863–1.055 | Diagnostic |
| 65,536 | Scope | 4,597.95 | 5,153.92 | 18.88 | 243.49× (207.517–272.555) | 0.811–1.072 | Diagnostic |
| 65,536 | Local | 4,597.95 | 5,153.92 | 34.41 | 133.61× (121.678–163.162) | 0.811–1.072 | Diagnostic |
| 732,246 | Scope | 54,011.52 | 53,400.00 | 171.96 | 314.09× (226.580–350.815) | 0.918–1.055 | Diagnostic |
| 732,246 | Local | 54,011.52 | 53,400.00 | 393.68 | 137.20× (121.833–160.007) | 0.918–1.055 | Diagnostic |

## File to separation, CPU time

| Rows | Method | A | B | Candidate | Ratio and interval | A/B interval | Screen |
|---:|---|---:|---:|---:|---:|---:|---|
| 8,192 | Scope | 1,291.58 | 1,315.53 | 28.44 | 45.42× (44.078–48.958) | 0.954–1.121 | Diagnostic |
| 8,192 | Local | 1,291.58 | 1,315.53 | 27.56 | 46.87× (40.605–52.316) | 0.954–1.121 | Diagnostic |
| 65,536 | Scope | 10,675.42 | 11,360.91 | 92.88 | 114.93× (102.599–123.113) | 0.898–0.992 | Diagnostic |
| 65,536 | Local | 10,675.42 | 11,360.91 | 84.23 | 126.74× (104.300–141.089) | 0.898–0.992 | Diagnostic |
| 732,246 | Scope | 123,783.81 | 120,096.02 | 1,276.43 | 96.98× (82.984–117.639) | 0.954–1.062 | Diagnostic |
| 732,246 | Local | 123,783.81 | 120,096.02 | 846.56 | 146.22× (123.436–161.226) | 0.954–1.062 | Diagnostic |

## Maximum measured worker RSS in MiB

| Rows | Stock A | Stock B | Scope | Local |
|---:|---:|---:|---:|---:|
| 8,192 | 203.5 | 203.6 | 182.6 | 191.4 |
| 65,536 | 203.5 | 203.5 | 189.5 | 205.5 |
| 732,246 | 558.6 | 558.7 | 399.0 | 370.3 |

## Untimed full-file comparisons

| HEALPix k5 | Detections | Epochs | SHA-256 of angular separations in degrees |
|---:|---:|---:|---|
| 0 | 732,246 | 309 | `1a608e605485b4ef93e6556d41f60951839e197e098c6abe1ad9b94ad4d0f52e` |
| 1 | 742,254 | 311 | `d8934b148ef73d3b5e3347a234c4bb2147ef462a2be472e0ed08ac479decc092` |
| 2 | 727,762 | 309 | `6ea7f706de96af6a350951f991735b04cb4d72fea1a35332f901feedc1795fd1` |
| 3 | 795,171 | 309 | `48003716ac127e46148d586ab8882d1f5b18336eeb1112fd0fec352a470dd31c` |
| 4 | 759,256 | 321 | `1cfd19a9f32c89fa9a94597d9b3f06f0d4d857570a49c011051019c99d39ab69` |
| 5 | 742,205 | 355 | `3e88d70d46bdaf16db6fe86149eeab4ea4d7be560fdd849f57c34b1f5766a4f3` |

[Method](METHOD.md) · [Records](raw/) · [Interactive view](results.html)
