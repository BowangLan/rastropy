# Survey timing results

A and B are independent stock medians. Scope and Direct use the same time accelerator. Direct additionally changes the solar import and starts observing reuse at the subsequent transform. All times are milliseconds. Ratios use stock A and 95% paired percentile intervals.

## File to angular separation

| Rows | Epochs | Method | A | B | Candidate | Ratio and interval | A/B interval | 100× screen |
|---:|---:|---|---:|---:|---:|---:|---:|---|
| 8,192 | 32 | Scope | 1,260.41 | 1,407.19 | 31.48 | 40.03× (26.717–51.463) | 0.859–1.034 | Unstable control |
| 8,192 | 32 | Direct | 1,260.41 | 1,407.19 | 36.05 | 34.97× (31.171–47.659) | 0.859–1.034 | Unstable control |
| 65,536 | 101 | Scope | 10,273.00 | 10,110.23 | 131.33 | 78.23× (75.077–90.858) | 0.956–1.080 | Unstable control |
| 65,536 | 101 | Direct | 10,273.00 | 10,110.23 | 120.44 | 85.30× (77.910–91.977) | 0.956–1.080 | Unstable control |
| 732,246 | 309 | Scope | 123,404.92 | 122,725.44 | 2,047.48 | 60.27× (47.350–69.093) | 0.927–1.065 | Unstable control |
| 732,246 | 309 | Direct | 123,404.92 | 122,725.44 | 2,097.07 | 58.85× (50.620–66.349) | 0.927–1.065 | Unstable control |

## Solar calculation alone

| Rows | Epochs | Method | A | B | Candidate | Ratio and interval | A/B interval | 100× screen |
|---:|---:|---|---:|---:|---:|---:|---:|---|
| 8,192 | 32 | Scope | 722.06 | 799.02 | 9.31 | 77.53× (64.735–102.786) | 0.832–1.162 | Unstable control |
| 8,192 | 32 | Direct | 722.06 | 799.02 | 7.20 | 100.32× (84.819–130.536) | 0.832–1.162 | Unstable control |
| 65,536 | 101 | Scope | 5,918.07 | 5,725.10 | 50.19 | 117.91× (99.969–130.190) | 0.925–1.086 | Unstable control |
| 65,536 | 101 | Direct | 5,918.07 | 5,725.10 | 21.12 | 280.16× (246.875–328.356) | 0.925–1.086 | Unstable control |
| 732,246 | 309 | Scope | 69,083.76 | 68,174.65 | 854.73 | 80.83× (54.707–103.488) | 0.906–1.105 | Unstable control |
| 732,246 | 309 | Direct | 69,083.76 | 68,174.65 | 91.28 | 756.87× (398.740–823.741) | 0.906–1.105 | Unstable control |

## Fermi control

The 8,192 distinct UTC epochs took 698.51 ms and 670.79 ms with stock and 719.53 ms with the scopes. A/C was 0.971× (0.898–1.088). The stock A/B interval was 0.774–1.074. The timer includes scope lifetime around the solar calculation on prepared times.

## Largest process RSS per arm in MiB

| Input | Stock A | Stock B | Scope | Direct |
|---|---:|---:|---:|---:|
| medium | 177.9 | 177.5 | 179.4 | 198.1 |
| large | 201.6 | 201.2 | 204.6 | 224.7 |
| super | 557.6 | 557.6 | 537.6 | 546.9 |
| distinct | 152.8 | 152.9 | 154.1 | — |

Data include complete workers with imports and result checks. [Method and scoring](METHOD.md) · [Worker journals](raw/) · [Interactive view](results.html)
