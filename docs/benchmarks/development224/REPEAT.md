# Repeatability across the two wheels

Each row uses the original Astropy baseline in both runs. A check mark
requires a faster verdict in **both** runs. The overlap column compares
the two paired 95% intervals descriptively. Neither test quantifies a
causal effect of changing the import. The two runs used the same host
at different times. We did not pool samples, discard a slower run,
or use the better of two timings to decide success.

| Workflow | Earlier | Result | Final | Result | Faster twice | Intervals overlap |
| --- | ---: | --- | ---: | --- | :---: | :---: |
| SDSS · rank | 76.49× | faster | 84.54× | faster | ✓ | yes |
| SDSS · Table.read | 14.94× | faster | 15.32× | Inconclusive (A/A) | — | yes |
| SDSS · loadtxt | 2.40× | Inconclusive (A/A) | 2.34× | Inconclusive (A/A) | — | yes |
| SDSS · prepared | 33.87× | Inconclusive (A/A) | 34.75× | Excluded (CPU) | — | yes |
| Float64 · 100k | 3.69× | faster | 1.58× | faster | ✓ | yes |
| Float64 · 1M | 6.99× | Inconclusive (A/A) | 3.61× | Inconclusive (A/A) | — | yes |
| Float64 · 4.19M | 2.61× | Inconclusive (A/A) | 12.54× | faster | — | no |
| Float32 · 100k | 1.64× | faster | 1.67× | Inconclusive (A/A) | — | yes |
| Float32 · 1M | 2.44× | Inconclusive (A/A) | 2.28× | faster | — | yes |
| Float32 · 4.19M | 2.90× | faster | 3.92× | Inconclusive (A/A) | — | yes |
| List · 100k | 67.23× | Inconclusive (A/A) | 63.98× | faster | — | yes |
| List · 1M | 9.53× | Inconclusive (A/A) | 17.09× | faster | — | yes |
| List · 4.19M | 4.95× | Inconclusive (A/A) | 5.20× | faster | — | yes |
| Build list · 100k | 7.03× | Inconclusive (A/A) | 8.85× | Inconclusive (A/A) | — | yes |
| Build list · 1M | 5.43× | Inconclusive (A/A) | 5.98× | faster | — | yes |
| Build list · 4.19M | 3.50× | Inconclusive (A/A) | 3.67× | Inconclusive (A/A) | — | yes |

2 of 16 measurements passed the faster screen twice.

[Earlier measurements](METRICS.md) · [Final measurements](final/METRICS.md)
