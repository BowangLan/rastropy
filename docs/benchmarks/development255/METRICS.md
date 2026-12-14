# Paired timings

Each column is the median elapsed time in seconds over fresh workers.
A and B are independent stock controls. C uses original imports in the scope.
D uses the local WCS subclass. Peak memory covers the largest whole worker in MiB.
The estimators are included in the tutorial.

| Work | Rounds | A | B | C | D | Peak |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Whole tutorial | 6 | 336.807155 | 337.987757 | 330.883112 | — | 258.3 |
| Flux estimators only | 6 | 312.486986 | 312.765435 | 305.659704 | — | 258.3 |
| 512 stamps | 8 | 0.270171 | 0.267222 | 0.210432 | 0.210257 | 118.7 |
| 4,096 stamps | 8 | 2.166225 | 2.133614 | 1.763959 | 1.684962 | 118.6 |
| 30,129 stamps | 8 | 16.240750 | 16.357250 | 13.292739 | 13.737281 | 119.6 |

## Speed ratios

Ratios divide the median for the first role by that for the second.
Brackets give paired 95% bootstrap intervals across rounds.
A stable stock repeat requires the entire interval in [0.95, 1.05].
Direction uses the separate rule in the [design](design.md).

| Work | A/B | Stable | A/C | Direction | A/D | Direction | C/D |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Whole tutorial | 0.997× [0.958, 1.036] | yes | 1.018× [0.979, 1.059] | inconclusive | — | — | — |
| Flux estimators only | 0.999× [0.955, 1.037] | yes | 1.022× [0.981, 1.068] | inconclusive | — | — | — |
| 512 stamps | 1.011× [0.887, 1.108] | no | 1.284× [1.054, 1.402] | faster | 1.285× [1.171, 1.354] | faster | 1.001× [0.918, 1.195] |
| 4,096 stamps | 1.015× [0.967, 1.081] | no | 1.228× [1.150, 1.388] | faster | 1.286× [1.170, 1.405] | faster | 1.047× [0.938, 1.090] |
| 30,129 stamps | 0.993× [0.934, 1.103] | no | 1.222× [1.169, 1.351] | faster | 1.182× [1.095, 1.309] | faster | 0.968× [0.907, 0.979] |

## Median CPU seconds

| Work | A | B | C | D |
| --- | ---: | ---: | ---: | ---: |
| Whole tutorial | 336.535223 | 337.726172 | 330.557744 | — |
| 512 stamps | 0.270040 | 0.267103 | 0.210407 | 0.210141 |
| 4,096 stamps | 2.165654 | 2.132799 | 1.763228 | 1.684323 |
| 30,129 stamps | 16.219402 | 16.350102 | 13.280867 | 13.725538 |
