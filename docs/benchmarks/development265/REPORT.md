# Unit conversion measurements

Times are medians in milliseconds. A/A compares the two stock Astropy arms.
The ratio compares stock Astropy with the scope. The interval resamples
seven paired rounds. The hoisted column uses one Astropy unit per batch.
See [method and scope](README.md) and [individual rounds](measurements.json).

| Case | Tier | Count | Stock | Scope | Hoist | A/A | Ratio | 95% CI | Verdict |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| `unit_search_si` | medium | 64 | 294.91 | 10.24 | 4.67 | 0.983 | 28.80× | 21.06–41.23 | faster |
| `unit_search_cgs` | medium | 64 | 1216.89 | 21.69 | 16.12 | 1.005 | 56.11× | 39.98–60.44 | faster |
| `critical_density_grid` | medium | 100,000 | 655.65 | 71.58 | — | 0.976 | 9.16× | 6.60–10.46 | faster |
| `gammapy_pwn` | medium | 100,000 | 573.17 | 322.11 | — | 0.972 | 1.78× | 1.67–2.82 | faster |
| `unit_search_si` | large | 256 | 1579.34 | 48.37 | 8.00 | 1.078 | 32.65× | 17.75–58.41 | inconclusive |
| `unit_search_cgs` | large | 256 | 5491.39 | 32.25 | 20.04 | 1.042 | 170.30× | 127.44–232.92 | faster |
| `critical_density_grid` | large | 1,000,000 | 1567.36 | 168.49 | — | 1.158 | 9.30× | 6.94–11.94 | inconclusive |
| `gammapy_pwn` | large | 1,000,000 | 1313.98 | 966.27 | — | 0.944 | 1.36× | 1.13–2.38 | inconclusive |
| `unit_search_si` | super | 1,024 | 6335.23 | 107.72 | 6.16 | 0.983 | 58.81× | 40.54–68.64 | faster |
| `unit_search_cgs` | super | 1,024 | 25410.47 | 79.56 | 16.76 | 1.015 | 319.37× | 210.57–341.38 | faster |
| `critical_density_grid` | super | 10,155,168 | 3631.27 | 1023.60 | — | 1.110 | 3.55× | 2.77–3.72 | inconclusive |
| `gammapy_pwn` | super | 10,000,000 | 5623.78 | 3709.54 | — | 1.235 | 1.52× | 0.92–1.83 | inconclusive |
