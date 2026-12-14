# Stacking Fermi, H.E.S.S. and ZTF tables

For **one million Fermi photons**, the median Gammapy stack fell
from **77.3 ms to 20.8 ms**. Starting from the FITS file and ending
with an energy selection, the medians were **693 ms and 550 ms**.
The complete operation sped up 1.26× with a paired 95% interval
of 1.02–1.40×. This includes reading, preparing timestamps, splitting
runs, constructing event lists, stacking and selecting photons.

The clearest limitation was a **slowdown on numeric columns alone**
at 3,776,789 rows. The median rose from 57 ms to 99 ms. At that size
the Time-only case improved from 309 ms to 35 ms. Including both column
kinds in Gammapy gave a 7.09× point estimate, but the two stock controls
differed by 12%. The combined result is inconclusive.

[Full timings and controls](METRICS.md) ·
[Interactive comparisons](timings.html) ·
[Verified records](AUDIT.json) ·
[Usage](../../stacking.md) ·
[Proof limits](PROOF.md) ·
[Reproduction with uv](REPRODUCE.md)

## Why stacking

[Astropy's table operations guide](https://docs.astropy.org/en/stable/table/operations.html)
describes exact, inner and outer stacking. The online guide consulted
was for 8.0.3. All comparisons here use the installed 7.2.4 reference.
The [public source scan](../development229/raw/calls.json) found 19
calls in four downstream projects. We exercised both
[Gammapy 2.2 implementations](https://github.com/gammapy/gammapy/blob/v2.2/gammapy/data/event_list.py#L164-L196),
which use a previously imported alias of `astropy.table.vstack`.

The [profile](raw/pilot.log) attributed 43 of 59 ms on 350,000
events to constructing a placeholder Time column before overwriting
it. The [adapter](../../../src/rastropy/table/_stack.py) constructs
the display and metadata template at zero length. Rust copies the
two original date components separately. The [kernel](../../../rust/src/stack.rs)
also packs numeric columns, reversing each component when necessary.
Astropy still inserts and owns the resulting columns. This costs an
extra copy compared with handing off a finished array.

A [separate diagnostic](raw/direct-probe.py.txt) used NumPy concatenation
and `add_column(copy=False)` on the five observed numeric fields.
Its [five exploratory trials](raw/direct-probe.log) suggest reducing
copies is worth testing. The three Boolean fields identify Astropy,
the measured implementation and the diagnostic respectively, followed
by elapsed seconds. It checked the data, unit label, dtype and flags.
It lacks the metadata rules, argument validation, balanced controls
and failure tests required for public use. It contributes no reported
speedup and is absent from the wheel.

## Real datasets and scope

* **Fermi LAT.** The [instrument paper](https://arxiv.org/abs/1206.1896)
  describes the event data. The [week 448 FITS product](https://heasarc.gsfc.nasa.gov/FTP/fermi/data/lat/weekly/photon/lat_photon_weekly_w448_p305_v001.fits)
  contains 3,776,789 photons. We used contiguous prefixes of 100,000,
  one million and all rows. These split into 5, 22 and 106 runs.
  The [benchmark](../../../benchmarks/fermi_stack.py) includes
  numeric-only and time-only Astropy calls, prepared Gammapy stacks,
  and a pipeline selecting energies from 1 GeV inclusive to 100 GeV
  exclusive. On the full file the last case took 3.389 s and 2.585 s,
  with inconclusive controls. The [direct FITS check](raw/oracle.json)
  confirmed all 328,009 selected events, both stored time parts and
  the other five fields. The largest discrepancy in the separate
  elapsed mission seconds calculation was under 9 picoseconds.
* **H.E.S.S.** The [public test release](https://arxiv.org/abs/1810.04516)
  includes four observations of the Crab Nebula. The [state check](hess.py)
  used both in-place stacking and `EventList.from_stack`. All 30,129
  events, the 1,131 within 0.2° of the chosen center, 46 metadata
  warnings per procedure, input data and later edits matched. The
  all-at-once operation and first in-place append used Rust. Further
  appends combined native output with big-endian FITS columns and
  delegated. The [saved observations](raw/hess.json) are untimed.
* **ZTF DR24.** The [IRSA survey](https://irsa.ipac.caltech.edu/Missions/ztf.html)
  supplies the [input shard](../../../benchmarks/ztf.py). With 8,192
  individual light curves the stack improved from 1.077 s to 0.431 s
  (2.50×). For the full 899,259 objects prepared as 879 tables, all
  18,700,759 measurements matched across all five columns. That
  timing changed direction between builds. Both estimates were
  inconclusive. These [timings](survey.md) exclude Parquet decoding.

## Evidence and caveats

We used the [Fermi design](design.md) and [ZTF design](survey.md).
Each build includes 270 timed trials and 45 warmups with two identical
Astropy roles, balanced execution order and six paired rounds.
The candidate includes entering and exiting the context. The process
used one numerical thread pinned to logical CPU 2. Other tests and
builds could run on separate CPUs. The machine was shared. Caches
were warm. The six-round intervals have limited precision. Comparing
several cases also increases the chance of spurious findings.

The [final wheel](rastropy-0.13.0-cp312-cp312-manylinux_2_38_x86_64.whl)
and [source package](rastropy-0.13.0.tar.gz) reproduce all 67 installed
payloads on the build host. The [original build](initial/raw/complete.log)
had four stale import expectations and one ambient-state failure
in a guard-cleanup test. The serialized x87 history differed at byte
22. Both installations passed all 19 [isolated ambient checks](raw/ambient.log)
and the final suite passed. The original discrepancy remains unexplained.
We also reproduced a pickling error in the first wrapper, fixed its
module identity and tested all supported pickle protocols. The
verifier checks that only the Python table initializer changed in the
installed package between the two builds. The initial and repeated
timings are displayed separately.

The [final suite](raw/complete.log) passed 16,441 tests and 389
subtests with 11 warnings. The [Rust suite](raw/rust.log) passed
187 tests. Both [upstream runs](raw/upstream.log) passed the same
478 table and mixin tests, with 5 skips, 11 expected failures and
2 deselected per run. A [verifier test](raw/verifier-initial.log)
initially used the unchanged warmup marker as its attempted corruption.
After correcting that test, all 168 [verifier tests](raw/verifier.log)
passed. The [bounds check](raw/boundaries.json) matched at 65,536
pieces, 1,024 columns and a 512 MiB payload of 134,217,728 rows.
The [33 solver checks](raw/proof.json) apply to index arithmetic.
[Public behavior](PROOF.md) has differential evidence and unresolved
assumptions.

Five of the 15 final cases met the exploratory rule for improvement,
one for slowdown and nine were inconclusive. None passed the 100×
screen. The [API inventory](../../api-inventory.md) now has 39
guarded, 29 partial and 35 reference entries. This is a selected
inventory with shared implementations. The [ten-project profile](../../workflow-mix.md)
still has zero qualifying project votes, with nine required.
Stacking is one dependency of a larger scientific analysis. These
studies do not measure the population share of any workflow.
