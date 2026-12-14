# Controlled measurements

Median wall seconds and ratios of medians with paired 95% percentile intervals.
A and B run the same stock implementation in separate processes.
The speed screen also requires the control interval to stay within 5% of one.
C is the original-class comparison. E changes the class and D changes the input API.
Both are supplemental. See the [design](design.md) and [retained trials](raw/measure/workers.jsonl).

## ZTF variability catalog · File through outputs

| Size | Arm | Seconds | A / arm and interval | Direction | 100× screen |
|---|---|---:|---|---|---|
| medium | A · Astropy | 9.850784 | — | — | — |
| medium | B · Stock control | 10.220178 | 0.964× [0.926, 1.034] | noisy | — |
| medium | C · Original classes with scope | 0.965360 | 10.204× [8.745, 11.690] | faster | no |
| medium | E · Local table subclass | 0.724840 | 13.590× [9.797, 15.000] | faster | no |
| medium | D · Packed API | 0.095768 | 102.861× [84.797, 132.217] | faster | no |
| large | A · Astropy | 51.164823 | — | — | — |
| large | B · Stock control | 51.285122 | 0.998× [0.933, 1.151] | noisy | — |
| large | C · Original classes with scope | 1.386880 | 36.892× [31.142, 46.073] | faster | no |
| large | E · Local table subclass | 1.365850 | 37.460× [36.776, 44.575] | faster | no |
| large | D · Packed API | 0.325517 | 157.180× [111.452, 191.522] | faster | no |
| super | A · Astropy | 366.787958 | — | — | — |
| super | B · Stock control | 373.383130 | 0.982× [0.909, 1.004] | noisy | — |
| super | C · Original classes with scope | 6.665094 | 55.031× [46.073, 65.555] | faster | no |
| super | E · Local table subclass | 7.316845 | 50.129× [39.324, 57.037] | faster | no |
| super | D · Packed API | 3.186005 | 115.125× [85.683, 127.603] | faster | no |

## ZTF variability catalog · Both estimators

A, B, C and E start with an existing grouping. D starts with packed visits and sorts inside each aggregate.

| Size | Arm | Seconds | A / arm and interval | Direction | 100× screen |
|---|---|---:|---|---|---|
| medium | A · Astropy | 8.951077 | — | — | — |
| medium | B · Stock control | 9.185048 | 0.975× [0.946, 1.033] | noisy | — |
| medium | C · Original classes with scope | 0.037535 | 238.474× [215.765, 262.164] | faster | no |
| medium | E · Local table subclass | 0.034774 | 257.404× [229.771, 295.294] | faster | no |
| medium | D · Packed API | 0.039284 | 227.854× [214.232, 302.411] | faster | no |
| large | A · Astropy | 48.788767 | — | — | — |
| large | B · Stock control | 48.360261 | 1.009× [0.940, 1.096] | noisy | — |
| large | C · Original classes with scope | 0.171304 | 284.807× [244.504, 311.641] | faster | no |
| large | E · Local table subclass | 0.169821 | 287.294× [126.818, 304.549] | faster | no |
| large | D · Packed API | 0.232339 | 209.990× [179.983, 242.478] | faster | no |
| super | A · Astropy | 347.857508 | — | — | — |
| super | B · Stock control | 352.525391 | 0.987× [0.913, 1.000] | noisy | — |
| super | C · Original classes with scope | 2.428687 | 143.229× [132.808, 162.195] | faster | no |
| super | E · Local table subclass | 2.369312 | 146.818× [83.188, 148.569] | faster | no |
| super | D · Packed API | 2.733729 | 127.247× [92.341, 146.748] | faster | no |

## Photutils box estimators · File through outputs

| Size | Arm | Seconds | A / arm and interval | Direction | 100× screen |
|---|---|---:|---|---|---|
| medium | A · Astropy | 0.182614 | — | — | — |
| medium | B · Stock control | 0.187279 | 0.975× [0.800, 1.067] | noisy | — |
| medium | C · Original classes with scope | 0.071982 | 2.537× [2.039, 3.239] | faster | no |
| large | A · Astropy | 1.426257 | — | — | — |
| large | B · Stock control | 1.373221 | 1.039× [0.711, 1.307] | noisy | — |
| large | C · Original classes with scope | 0.422508 | 3.376× [3.138, 3.946] | faster | no |
| super | A · Astropy | 9.759637 | — | — | — |
| super | B · Stock control | 8.740792 | 1.117× [0.989, 1.198] | noisy | — |
| super | C · Original classes with scope | 2.196896 | 4.442× [4.162, 4.837] | inconclusive | no |

## Photutils box estimators · Both estimators

| Size | Arm | Seconds | A / arm and interval | Direction | 100× screen |
|---|---|---:|---|---|---|
| medium | A · Astropy | 0.160174 | — | — | — |
| medium | B · Stock control | 0.160641 | 0.997× [0.789, 1.057] | noisy | — |
| medium | C · Original classes with scope | 0.048225 | 3.321× [2.399, 4.274] | faster | no |
| large | A · Astropy | 1.388802 | — | — | — |
| large | B · Stock control | 1.337346 | 1.038× [0.715, 1.318] | noisy | — |
| large | C · Original classes with scope | 0.382747 | 3.629× [3.309, 4.194] | faster | no |
| super | A · Astropy | 9.688640 | — | — | — |
| super | B · Stock control | 8.683250 | 1.116× [0.990, 1.197] | noisy | — |
| super | C · Original classes with scope | 2.125030 | 4.559× [4.275, 4.950] | inconclusive | no |

## Photutils Background2D maps · File through outputs

| Size | Arm | Seconds | A / arm and interval | Direction | 100× screen |
|---|---|---:|---|---|---|
| medium | A · Astropy | 0.125395 | — | — | — |
| medium | B · Stock control | 0.122238 | 1.026× [0.954, 1.232] | noisy | — |
| medium | C · Original classes with scope | 0.122687 | 1.022× [0.901, 1.156] | inconclusive | no |
| large | A · Astropy | 0.813329 | — | — | — |
| large | B · Stock control | 0.797828 | 1.019× [0.915, 1.096] | noisy | — |
| large | C · Original classes with scope | 0.785423 | 1.036× [0.939, 1.141] | inconclusive | no |
| super | A · Astropy | 3.304282 | — | — | — |
| super | B · Stock control | 3.201635 | 1.032× [0.971, 1.113] | noisy | — |
| super | C · Original classes with scope | 3.330995 | 0.992× [0.913, 1.104] | inconclusive | no |

## Stage medians and peak memory

Seconds per stage. Medians need not add to the total. The process high-water mark includes
imports and validation. The packed path omits the grouping step.

### ZTF variability catalog

| Size | Arm | read | group | location | scale | select | Peak MiB |
|---|---|---:|---:|---:|---:|---:|---:|
| medium | A | 0.685336 | 0.202353 | 3.985231 | 4.906596 | 0.000241 | 296.2 |
| medium | B | 0.828633 | 0.222159 | 4.072457 | 4.837022 | 0.000251 | 296.3 |
| medium | C | 0.918442 | 0.011847 | 0.016731 | 0.020667 | 0.000606 | 299.4 |
| medium | D | 0.055390 | — | 0.014548 | 0.022792 | 0.000468 | 126.0 |
| medium | E | 0.677969 | 0.010919 | 0.015431 | 0.019387 | 0.000345 | 298.2 |
| large | A | 0.798124 | 1.392972 | 21.171164 | 27.259851 | 0.000991 | 378.5 |
| large | B | 1.022847 | 1.475325 | 21.482578 | 26.369277 | 0.000901 | 378.4 |
| large | C | 1.185157 | 0.030538 | 0.068784 | 0.104787 | 0.000855 | 368.7 |
| large | D | 0.092493 | — | 0.086480 | 0.144938 | 0.001088 | 132.4 |
| large | E | 1.049894 | 0.029814 | 0.066394 | 0.104900 | 0.000649 | 367.4 |
| super | A | 2.409683 | 18.445568 | 159.308299 | 186.421438 | 0.002867 | 1282.1 |
| super | B | 2.644856 | 17.804633 | 158.898996 | 193.626396 | 0.002931 | 1282.2 |
| super | C | 3.251134 | 0.897282 | 0.929263 | 1.324145 | 0.004606 | 1124.1 |
| super | D | 0.495226 | — | 1.199007 | 1.745088 | 0.003239 | 387.0 |
| super | E | 3.635852 | 1.313509 | 1.020021 | 1.397095 | 0.003240 | 1123.1 |

### Photutils box estimators

| Size | Arm | read | location | scale | Peak MiB |
|---|---|---:|---:|---:|---:|
| medium | A | 0.024296 | 0.080735 | 0.080339 | 133.4 |
| medium | B | 0.023189 | 0.080111 | 0.080530 | 133.5 |
| medium | C | 0.022997 | 0.023649 | 0.024554 | 135.2 |
| large | A | 0.034941 | 0.616747 | 0.767241 | 236.9 |
| large | B | 0.035875 | 0.591725 | 0.745621 | 236.9 |
| large | C | 0.035240 | 0.161969 | 0.215090 | 166.4 |
| super | A | 0.059930 | 4.311537 | 5.040656 | 658.9 |
| super | B | 0.056790 | 3.937130 | 4.616245 | 658.9 |
| super | C | 0.067088 | 0.950192 | 1.162300 | 340.6 |

### Photutils Background2D maps

| Size | Arm | read | fit | render | Peak MiB |
|---|---|---:|---:|---:|---:|
| medium | A | 0.025169 | 0.036810 | 0.065109 | 135.3 |
| medium | B | 0.022120 | 0.034147 | 0.064185 | 135.4 |
| medium | C | 0.023279 | 0.034015 | 0.064313 | 136.8 |
| large | A | 0.031081 | 0.251548 | 0.531803 | 156.4 |
| large | B | 0.029506 | 0.235350 | 0.505243 | 156.2 |
| large | C | 0.026620 | 0.234794 | 0.507433 | 157.8 |
| super | A | 0.045555 | 1.125958 | 2.125439 | 276.0 |
| super | B | 0.044177 | 1.106705 | 2.019588 | 276.0 |
| super | C | 0.046685 | 1.168134 | 2.101472 | 277.3 |
