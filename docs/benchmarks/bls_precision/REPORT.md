# Two representations of the same trial grid

[What changed](README.md) · [Method](METHOD.md) · [Changed observations](changed.csv)

The 33 sources have 20,879 distinct source and exposure pairs.
The two searches shared 3,038 in-window observations.
37 left a window and 35 entered after rounding.
The table below scores each star once, using the selected maximum.

| Outcome | Changed | Compared |
|---|---:|---:|
| Winning band | 0 | 33 |
| First winning grid index | 9 | 33 |
| First winning period in days | 33 | 33 |
| Maximum power | 10 | 33 |
| Number of equal maxima | 3 | 33 |
| Observation mask | 6 | 33 |
| Post-search decision | 0 | 33 |
| Period match | 0 | 15 |

The original grid passed 25 candidates through the post-search cuts and
matched 5 periods. The rounded grid passed 25 and matched 5.
The post-search decision is evaluated for every star, including those
that would fail the initial variability screen.

| Band and index | Same mask | Changed mask |
|---|---:|---:|
| Same | 24 | 0 |
| Changed | 3 | 6 |

## Each band considered independently

A source contributes to both rows. The maximum displacement measures
the largest frequency change in units of that star's nominal grid
spacing. Repeated frequencies count adjacent pairs with identical
binary32 storage within the same star and band.

| Band | Trials | Repeats | Max shift | Power changed | Index changed | Mask changed |
|---|---:|---:|---:|---:|---:|---:|
| Short | 61,278,615 | 0 | 0.098906 | 22 | 16 | 22 |
| Long | 367,671,600 | 0 | 0.494529 | 10 | 9 | 6 |

## Every selected peak

The first link opens the archived original search, the second the
rounded search. Index shifts follow increasing frequency. **Out**
and **In** compare observation IDs, even when the counts are equal.
The error columns measure distance from the Keller Table 1 period in
nominal frequency steps. The one-step rule uses the unrounded error.
A dash marks systems outside the fixed set of 15 labels.

| Source | Band | First index | Rounded index | Shift | Power changed | Out | In | Cuts¹ | Error | New error | Match¹ |
|---|---|---:|---:|---:|---|---:|---:|---|---:|---:|---|
| J1637+4917 | long | [1,627,694](../keller_sample/target00.json) | [1,627,694](cast00.json) | 0 | No | 0 | 0 | Yes | 0.1907 | 0.1455 | Yes |
| J0219+4623 | long | [804,207](../keller_sample/target01.json) | [804,207](cast01.json) | 0 | No | 0 | 0 | Yes | 2.7716 | 2.7562 | No |
| J2212+5347 | long | [897,833](../keller_sample/target02.json) | [897,833](cast02.json) | 0 | No | 0 | 0 | Yes | 1.9933 | 2.0027 | No |
| J1356+5705 | long | [2,764,973](../keller_sample/target03.json) | [2,764,973](cast03.json) | 0 | No | 0 | 0 | Yes | 2,030,671.3274 | 2,030,671.2586 | No |
| J1747+5529 | long | [693,965](../keller_sample/target04.json) | [693,965](cast04.json) | 0 | No | 0 | 0 | Yes | 0.2329 | 0.1906 | Yes |
| J2048+1930 | long | [677,847](../keller_sample/target05.json) | [677,847](cast05.json) | 0 | No | 0 | 0 | Yes | 14.2835 | 14.2863 | No |
| J1758+7642 | long | [649,069](../keller_sample/target06.json) | [649,069](cast06.json) | 0 | No | 0 | 0 | Yes | 0.7615 | 0.7845 | Yes |
| J0609+3652 | long | [660,182](../keller_sample/target07.json) | [660,182](cast07.json) | 0 | No | 0 | 0 | Yes | 5.5295 | 5.4827 | No |
| J1100+5210 | long | [638,006](../keller_sample/target08.json) | [638,006](cast08.json) | 0 | No | 0 | 0 | Yes | 5.7738 | 5.8289 | No |
| J1513+7037 | long | [10,998,343](../keller_sample/target09.json) | [10,998,344](cast09.json) | +1 | Yes | 1 | 1 | No | 10,420,155.4155 | 10,420,156.5705 | No |
| J1844+4857 | long | [475,136](../keller_sample/target10.json) | [475,136](cast10.json) | 0 | No | 0 | 0 | Yes | 4.7401 | 4.7017 | No |
| J1644+2434 | long | [289,433](../keller_sample/target11.json) | [289,433](cast11.json) | 0 | No | 0 | 0 | Yes | 7.9945 | 8.0495 | No |
| J2036+5506 | long | [286,078](../keller_sample/target12.json) | [286,078](cast12.json) | 0 | No | 0 | 0 | Yes | 2.8455 | 2.7939 | No |
| J2219+5628 | long | [172,172](../keller_sample/target13.json) | [172,172](cast13.json) | 0 | No | 0 | 0 | Yes | 0.1223 | 0.1061 | Yes |
| J1724+6044 | long | [154,131](../keller_sample/target14.json) | [154,131](cast14.json) | 0 | No | 0 | 0 | Yes | 0.6055 | 0.6354 | Yes |
| J2131+4654 | long | [675,304](../keller_sample/target15.json) | [675,304](cast15.json) | 0 | Yes | 0 | 0 | Yes | — | — | — |
| J1920+2722 | long | [412,591](../keller_sample/target16.json) | [412,591](cast16.json) | 0 | Yes | 0 | 0 | Yes | — | — | — |
| J1936+3710 | long | [99,246](../keller_sample/target17.json) | [99,246](cast17.json) | 0 | No | 0 | 0 | Yes | — | — | — |
| J0113+2257 | long | [81,714](../keller_sample/target18.json) | [81,714](cast18.json) | 0 | No | 0 | 0 | Yes | — | — | — |
| J0538+1953 | long | [11,454,721](../keller_sample/target19.json) | [11,454,720](cast19.json) | -1 | No | 0 | 0 | No | — | — | — |
| J0722-1839 | short | [271,079](../keller_sample/target20.json) | [271,079](cast20.json) | 0 | No | 0 | 0 | Yes | — | — | — |
| J0935+1619 | long | [723,278](../keller_sample/target21.json) | [723,278](cast21.json) | 0 | No | 0 | 0 | Yes | — | — | — |
| NZ_Boo | long | [888,818](../keller_sample/target22.json) | [888,817](cast22.json) | -1 | Yes | 0 | 0 | Yes | — | — | — |
| OV_Boo | long | [1,471,266](../keller_sample/target23.json) | [1,471,265](cast23.json) | -1 | Yes | 0 | 0 | Yes | — | — | — |
| Gaia14aae | long | [2,390,831](../keller_sample/target24.json) | [2,390,831](cast24.json) | 0 | No | 0 | 0 | Yes | — | — | — |
| J1901+5309 | long | [3,258,081](../keller_sample/target25.json) | [3,258,080](cast25.json) | -1 | Yes | 5 | 0 | Yes | — | — | — |
| WZ_Sge | long | [3,062,232](../keller_sample/target26.json) | [3,062,232](cast26.json) | 0 | No | 0 | 0 | Yes | — | — | — |
| J1539+5027 | short | [1,384,301](../keller_sample/target27.json) | [1,384,298](cast27.json) | -3 | Yes | 19 | 22 | No | — | — | — |
| J1749+0924 | long | [9,923,395](../keller_sample/target28.json) | [9,923,395](cast28.json) | 0 | No | 0 | 0 | No | — | — | — |
| J1905+3134 | long | [8,937,612](../keller_sample/target29.json) | [8,937,614](cast29.json) | +2 | Yes | 0 | 2 | No | — | — | — |
| J1946+3203 | long | [9,303,105](../keller_sample/target30.json) | [9,303,120](cast30.json) | +15 | Yes | 11 | 10 | No | — | — | — |
| J2029+1534 | long | [9,717,034](../keller_sample/target31.json) | [9,717,034](cast31.json) | 0 | No | 0 | 0 | No | — | — | — |
| J2055+4651 | long | [5,201,627](../keller_sample/target32.json) | [5,201,626](cast32.json) | -1 | Yes | 1 | 0 | No | — | — | — |

¹ A single answer applies to both grids. A change would be written
as the original decision followed by the rounded decision.

## Reading the exposure list

The [CSV](changed.csv) uses the source name and ZTF exposure identifier
as a key. `position` counts from zero within the frozen source.
`hjd` is heliocentric Julian date. `mag` is the aligned magnitude,
`error` the reported magnitude uncertainty. `before` and `after` are
signed time offsets from the nearest fitted center, divided by the
corresponding fitted duration. The transit test uses an open window
from −0.5 to +0.5 duration, evaluated before the display division.
`added` means the rounded grid includes the observation.
