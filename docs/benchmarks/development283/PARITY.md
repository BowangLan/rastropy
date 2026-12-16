# What changed between stock transit runs?

The two studies used the same 4,144 ZTF visits, pinned packages and survey
code. All three output hashes differed between the
[earlier archive](../development278/measurements.json) and the
[new ZTF run](ztf.json), including the stock processes. Within each run,
all four arms agreed on every recorded output. The difference deserved
a separate experiment because comparing to a single global golden hash
would have rejected an exact same-machine match.

## Two reproducible reference results

The [first stock-only job](https://github.com/BowangLan/rastropy/actions/runs/49778349195/job/153354748193)
ran three clean processes. A [second job](https://github.com/BowangLan/rastropy/actions/runs/49778680153/job/153355901753)
repeated it and retained the small integer offsets between positive flux
and error values. The [first observations](stock_probe.json) agree with
the [second observations](rounding.json). In both experiments the installed
NumPy reported `X86_V4` for float64 power by default. Setting
`NPY_DISABLE_CPU_FEATURES=X86_V4` chose `baseline(X86_V2)`.

* Default dispatch reproduced all three new stock hashes. Restricted
  dispatch reproduced all three earlier stock hashes.
* The survey converts magnitudes into normalized flux via
  `10.0 ** (-0.4 * (mag - median))`, then calculates errors. Changing
  dispatch changed 240 flux values and 200 errors. The largest absolute
  differences were 4.44×10⁻¹⁶ and 5.55×10⁻¹⁷ respectively.
* The largest absolute power change over 65,536 trial periods was
  1.07×10⁻¹³. Four transit times changed. Selected peak indices,
  in-transit masks and trial durations stayed identical. The fitted
  models had 688 changed entries, at most 2.23×10⁻¹⁶ apart.
* Replaying the default flux and error vectors with restricted dispatch
  reproduced every observed default input and output byte. This isolates
  a sufficient cause upstream of the BLS kernel. It cannot identify the
  precise CPU feature set on historical hosts that did not record it.

## Why four epochs moved

The [independent scalar replay](epochs.py) uses the archived integer
differences to reconstruct both populations on a single CPU. For each
population Rust reproduced the full Astropy result digest for all 32
objects, including every intermediate trial's transit time. The replay
also enumerated all starts and widths for each disputed trial and
verified the winning score and epoch against Astropy. All four came
from object 247204400004093. In both candidate windows the same two
visits were included. One window began at zero, the other crossed the
period boundary via the padded copy. Subtracting large prefix sums
can round differently from summing the same two observations directly.

| Zero-based trial | Included visit indices | Default winning start | Limited winning start | Score gaps in units of last place, default / limited |
|---:|---|---:|---:|---:|
| 214 | 0, 15 | 0 | 5,586 | 2 / 5 |
| 245 | 0, 9 | 5,973 | 0 | 3 / 6 |
| 543 | 0, 15 | 0 | 9,754 | 2 / 5 |
| 1682 | 0, 21 | 0 | 24,171 | 8 / 3 |

[The scores](epochs.json) compare each winner with the other population's
winning window rescored on the same inputs. These were strict differences.
Merging windows solely by membership or approximating ties would change
the reference behavior. A [32-row regression](../../../tests/test_transit_sparse.py)
moves one weight by a single floating-point step and checks the switch
across three grid representations for both objectives.

## Additional checks

The [real-input driver](../development278/real.py) checked both objectives
under worker limits one and three on the prepared [Kepler](kepler-real.json)
and [ZTF](ztf-real.json) inputs. All 136 comparisons and 2,395,008 returned
binary64 values including repeats matched the C implementation byte for
byte. Kepler used both requested worker counts. The smaller ZTF searches
used one. The independently captured fields agree with the
[previous observations](../development278/PROOF.md#reproducing-the-real-array-comparisons)
apart from the new native module identity. All 56 installed BLS tests
passed [unmodified](stock.json) and [scoped](current.json). The scoped
run recorded 14 accelerated likelihood and three accelerated SNR calls,
28 delegated calls and successful restoration.

## Reproduce

Use a Linux checkout with the [locked environments and data](METHOD.md).
The [stock workflow](../../../.github/workflows/transit-inputs.yml)
records CPU dispatch with no Rastropy installation. A machine with
only baseline dispatch may produce no differences. The following local
replay uses the archived differences with the baseline NumPy routine.
Set `ZTF_FILE` to the pinned part 558. For the real-input driver follow
the [earlier commands](../development278/PROOF.md#reproducing-the-real-array-comparisons)
with the current optimized build.

```sh
export PYTHONPATH="$PWD" PYTHONHASHSEED=0
study=docs/benchmarks/development283
tmp=$(mktemp -d)
uv sync --locked --extra benchmark-data --python 3.12.16 \
  --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
NPY_DISABLE_CPU_FEATURES=X86_V4 uv run --locked --no-sync python -B \
  "$study/epochs.py" "$ZTF_FILE" > "$tmp/epochs.json"
runner=docs/benchmarks/development215/upstream.py
uv run --locked --no-sync python -B "$runner" "$tmp/stock.json"
uv run --locked --no-sync python -B "$runner" "$tmp/current.json" --candidate
```

Compare the trial rows across machines separately from the build hash.
These experiments constrain the [proof obligations](PROOF.md) for the
tested configurations. They cannot establish platform-independent
numerical identity of magnitudes converted with different math libraries.

## Which inputs change the selected period?

The four-field study used a different period grid and different objects.
On that sample, 3 of 64 selected periods differed between the local
and hosted runs. Same-host outputs matched. A
[stock-only experiment](https://github.com/BowangLan/rastropy/actions/runs/49780153533/job/153361013693)
separately changed the trial periods and the flux and error vectors.
The [driver](selection.py) recorded integer differences between binary64
values at 382 of 512 trial periods, 244 of 5,194 fluxes and 200 errors.
The inputs and code are the same as in the [short search](HOLDOUT.md).

| Inputs used in the restricted process | Winning indices for objects 11, 21 and 36 | Full digest prefix |
|---|---|---|
| Restricted grid and photometry | 110, 120, 13 | `c7b3e71966` |
| Default grid only | 110, 120, 13 | `abf721e9d8` |
| Default photometry only | 66, 157, 16 | `f8972ea8ea` |
| Both default inputs | 66, 157, 16 | `8be11b5150` |

The final row exactly reproduces the unrestricted stock digest. All row
and trial indices are zero-based. In these observations the photometry
determined the winning indices. The grid also changed result bytes.
[The stock records](selection.json) show that each competing pair
selected the same two observations and differed by zero to four units
of last place in power. In each case one population had an exact tie
between the alternatives. The default and restricted inputs for object
11, for example, produced 1.61035 and 2.21241 days respectively, with
visits 6 and 77 inside both windows. A maximum supported by just two
visits is insufficient evidence of a periodic signal.

[The local Rust replay](peak-replay.json) reconstructed the four input
combinations and matched every stock digest. It also checked the first
index of each tied maximum and the exact fitted event masks for the
three affected objects. To repeat the 256 calls, set `out` to the folder
containing the [prepared curves](HOLDOUT.md) and use the release build.

```sh
PYTHONPATH="$PWD" NPY_DISABLE_CPU_FEATURES=X86_V4 uv run --locked --no-sync \
  python -B docs/benchmarks/development283/replay_peaks.py "$out/selected.npz"
```

The [fresh stock test](../../../.github/workflows/transit-peaks.yml)
uses separate processes. It may yield fewer or different changes on
other CPUs. For reproducible inference, record the actual period grid,
fluxes and errors along with the catalog and environment.

## Unresolved environment difference in the full suite

The [published build](https://github.com/BowangLan/rastropy/commit/6e1eff83b236d17ad450e3391a11236f5ee42544)
passed the [three CI profiles](https://github.com/BowangLan/rastropy/actions/runs/49781047201).
The hosted Python 3.12 profile had 24,323 passes, 1,003 skips and 389
passing subtests. The wider local run with the Parquet extra, including
pandas 3.1.2, had **one failure**, 25,307 passes, 18 skips and 389 passing
subtests. Neither the dependency difference nor the host difference
has been established as the cause.

The [strict pipeline guard test](../../../tests/test_guard_ambient.py#L98)
found a difference after read-only admission for time-series binning.
[The failure excerpt](guard-failure.txt) shows byte 22 of the serialized
state was zero instead of 16. This byte belongs to saved x87 instruction
history on this ABI. The [same signature](../development263/CHECKS.md#floating-point-environment)
was observed before these transit changes. The separate guard module
passed all 19 tests in isolation. Neither the test nor the guard was
changed. This observation limits claims about complete hidden state,
including in pipelines that use time-series binning.

The [Python diagnostic](../development258/ambient_control.py) on the same
binary compared 2,048 trials per operation. [Changed state images](ambient-control.json)
occurred in 0 immediate captures, 58 empty loops, 10 guard calls and 559
yields. The initial image already differed once in the loop group and once
in the yield group. These trials remain in the record. In a separate
[standalone C control](../development263/ambient.c) with no Python,
NumPy or Rastropy, [the instruction pointer became zero](ambient.json)
in 0 immediate captures, 83 integer loops, 17 yields and 806 sleeps per
1,024 trials. No control observed a change to errno, the control or status
words or MXCSR. A host effect can produce similar differences. These
controls cannot exclude a guard-specific effect or establish the cause
of the individual failed assertion.

To repeat the checks independently on Linux glibc x86-64, use an available
CPU number in place of 1 as needed. Counts of asynchronous changes vary.

```sh
uv sync --locked --python 3.12.16 --extra parquet \
  --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1 PYTHONHASHSEED=0 MPLBACKEND=Agg
uv run --locked --no-sync python -m pytest tests -q --tb=short
uv run --locked --no-sync python -m pytest -q tests/test_guard_ambient.py --tb=short
taskset -c 1 uv run --locked --no-sync python -B docs/benchmarks/development258/ambient_control.py
tmp=$(mktemp -d)
cc -std=c11 -O2 -fno-fast-math -frounding-math -Wall -Wextra -Werror \
  docs/benchmarks/development263/ambient.c -o "$tmp/ambient" -lm
taskset -c 1 "$tmp/ambient"
```
