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
