# Which unsigned FITS speedups repeated?

**15 of 16 tasks** were faster with Rastropy on both hosted runs.
The joint result was unavailable for **1 of 16**.
**0 of 16** cleared the 100× lower bound on both.

The [plan](REPLICATION.md) specified one fresh hosted measurement
using the same 44 exposures, code, 48-round schedule, controls and
output checks. We kept the [first run](REPORT.md) as the primary
result. The [repeat](REPEAT.md) stands on its own. The
[shared development machine](SECOND.md) is a third observation,
excluded from this two-run decision. No timings were pooled.

<picture>
  <source media="(max-width: 640px)" srcset="confirmation-mobile.svg">
  <img src="confirmation.svg" alt="15 of 16 tasks were faster on both hosted machines. 1 unavailable.">
</picture>

Compare the **share of Astropy time saved** on a common scale.
The upper bar is the original and the lower bar the repeat. A
speedup of 2× saves 50%, 5× saves 80% and 10× saves 90%.
Timing checks compare each method with a second worker on that
same run before comparing the two methods.

| Hosted run | Reported CPU | Faster | Slower | Inconclusive | Withheld |
|---|---|---:|---:|---:|---:|
| Original | AMD EPYC 9V74 80-Core Processor | 15 | 0 | 0 | 1 |
| Repeat | INTEL(R) XEON(R) PLATINUM 8573C | 16 | 0 | 0 | 0 |

## Paired speedup and 95% interval

Each cell compares the same original `fits.getdata` calls to
`rt.accelerate_fits_getdata(unsigned=True)` on that run.
The intervals measure within-run sampling variation.
A gain must qualify independently in each run.

| Workload | Original | Repeat | Joint decision |
|---|---:|---:|---|
| M13 · read five images | 1.606× [1.601647, 1.609225] | 2.346× [2.319348, 2.363913] | Both faster |
| M13 · disable mapping | 1.557× [1.550504, 1.565641] | 1.986× [1.966196, 2.008592] | Both faster |
| M13 · include headers | 1.561× [1.555169, 1.564923] | 2.258× [2.230623, 2.281735] | Both faster |
| M13 · sum and save | Withheld | 1.187× [1.178728, 1.192907] | Unavailable |
| JWST · read 15 DQ arrays | 6.174× [6.159908, 6.199249] | 6.344× [6.312085, 6.367980] | Both faster |
| JWST · disable mapping | 6.293× [6.261970, 6.317631] | 5.924× [5.904015, 5.949505] | Both faster |
| JWST · include headers | 5.791× [5.750622, 5.814639] | 6.098× [6.065609, 6.138062] | Both faster |
| JWST · count bad pixels | 5.544× [5.520541, 5.567942] | 5.266× [5.235766, 5.294096] | Both faster |
| JWST · read all five planes | 11.208× [11.172988, 11.235352] | 11.785× [11.710840, 11.807617] | Both faster |
| Palomar · VV124 | 1.502× [1.496002, 1.510450] | 2.291× [2.273929, 2.302689] | Both faster |
| Palomar · read six biases | 1.404× [1.401495, 1.408636] | 1.726× [1.718253, 1.732867] | Both faster |
| Palomar · disable mapping | 1.412× [1.409901, 1.414257] | 1.741× [1.726146, 1.757380] | Both faster |
| Palomar · mean and save | 1.174× [1.170513, 1.176672] | 1.251× [1.240464, 1.255913] | Both faster |
| Palomar · read 24 frames | 1.430× [1.427444, 1.433761] | 1.725× [1.714717, 1.734924] | Both faster |
| Palomar · 24 without mapping | 1.424× [1.416466, 1.431797] | 1.727× [1.719065, 1.742905] | Both faster |
| Palomar · inspect levels | 1.257× [1.250767, 1.264271] | 1.542× [1.530984, 1.551729] | Both faster |

Files, output digests, worker order and measured sources agree.
The machines can share a CPU model. These repeated observations
give no new [project votes](../../workflow-timings.md).
