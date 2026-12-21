# How to get the same WISE candidate file on another computer

**Share the prepared visits.** We ran Gaussian Bayesian Blocks on
823 WISE sources. Each machine produced identical Astropy and Rastropy
answers. Across machines, all 13,349 boundaries, selected candidates,
dates and their rank order agreed. The **scores** in the CSV could
differ in the last few digits. Holding the input photometry fixed
made the entire file reproducible in this study.

[Portable visit file](visits.npz) · [Original data and credits](../infrared_survey/METHOD.md#data-credit)
· [Example](../../../examples/wise_visits.py) · [Study design](METHOD.md)
· [Six configurations](records/index.json) · [All 238 scores](scores.csv)

## Try Astropy and Rastropy on the very same numbers

From a [locked checkout](../../../README.md#install-with-uv), run

```sh
dir=docs/benchmarks/wise_platform
hash=25de9efaac228b89275b26c116f3a8ea968f331c34def7fd2d9c08743d9b2f2d
out=$(mktemp -d)
uv run --locked --no-sync python -m examples.wise_visits fit "$dir/visits.npz" "$out/astropy.csv" --sha256 "$hash"
uv run --locked --no-sync python -m examples.wise_visits fit "$dir/visits.npz" "$out/rastropy.csv" --sha256 "$hash" --rust
cmp "$out/astropy.csv" "$out/rastropy.csv"
cmp "$out/astropy.csv" "$dir/records/47eb5b59de0383f0dadd1c821f7e33b7dce572fde2f7f8b9af58a9d76bba254f.csv"
```

The first `cmp` checks the two solvers locally. The second checks the
archived result. Both were silent on our test installation. The Rust
command also reported `rust measures 1610`. The file contains just
the source IDs, offsets, dates, two fluxes and errors per visit and the
number of contributing exposures. It has no reference dates, fitted
boundaries or selections. The loader rejects a wrong supplied digest,
unexpected fields, object arrays and inconsistent visit metadata.

To make your own archive, start with a local FITS file in the
[exposure format](../../../examples/infrared_search.py). For the same
public observations as this example, the first command creates one.

```sh
out=$(mktemp -d)
uv run --locked --no-sync python -m docs.benchmarks.infrared_survey.convert "$out/wise.fits"
uv run --locked --no-sync python -m examples.wise_visits pack "$out/wise.fits" "$out/visits.npz"
```

Keep the checksum printed by `pack` with the file and use **that**
value for `--sha256`. Use a trusted archive and checksum source.
Creating a new archive on another processor can change its numbers.
Archive compression can also change the file digest without changing
the arrays. The example requires new output paths.

## What changed across machines?

All six processes used the [public wheel for their platform](https://github.com/BowangLan/rastropy/releases/tag/preview-20261221-c4cadf2),
Astropy 7.2.4 and NumPy 2.5.5. They read the same 317,755 exposures,
retained the same 144,188 rows and formed 11,076 visits. We compared
three preparations **in each process**. Each preparation ran in
unmodified Astropy and then in a Rastropy scope with the same 1,610
fits. A separate check confirmed that the scope restored the original
function.

| System | CPython | Active NumPy power implementation | Native CSV | Scores differing from A |
|---|---|---|---|---:|
| Linux x86-64 | [3.11](records/x86311.json), [3.12](records/x86312.json) | X86_V4 | A | 0 |
| Linux x86-64 with selected features disabled | [3.11](records/x86311-limited.json), [3.12](records/x86312-limited.json) | baseline(X86_V2) | B | 77 |
| Linux ARM64 | [3.12](records/arm312.json) | baseline, NEON and ASIMD | B | 77 |
| Apple Silicon | [3.12](records/apple312.json) | baseline, NEON and ASIMD | C | 77 |

Files [A](records/23c4e2f0690919c9493ed12f7c670fe4bbcbd842b4b1032cc164043970a1566c.csv),
[B](records/47eb5b59de0383f0dadd1c821f7e33b7dce572fde2f7f8b9af58a9d76bba254f.csv)
and [C](records/3c687ebf5c700cd472adc86e23cdfd274a4df2f7b1971d8432e72c4abecc496e.csv)
are named by their SHA-256. B and C differ at just two candidates
(parent IDs 9314061 and 24547). An identical CPU feature label on two
systems does not identify every numerical operation.

| Stage | B versus A | C versus A | Largest relative change from A |
|---|---:|---:|---:|
| Exposure flux | 14,093 / 288,376 | 14,208 / 288,376 | 2.22 × 10⁻¹⁶ |
| Visit flux | 1,036 / 22,152 | 1,050 / 22,152 | 2.32 × 10⁻¹⁶ |
| Visit uncertainty | 1,564 / 22,152 | 1,577 / 22,152 | 1.40 × 10⁻¹⁴ |
| Bayesian Blocks edges | 0 / 13,349 | 0 / 13,349 | 0 |
| Candidate scores | 77 / 238 | 77 / 238 | 5.69 × 10⁻¹⁵ |
| Selection and date records | 0 / 823 | 0 / 823 | — |

The first recorded difference was in `10.0 ** (-0.4 * (mag - 12.0))`.
Each differing flux was one representable binary64 step from A.
Substituting only the [saved exposure fluxes](../infrared_survey/power.json)
for A gave file A on all machines. Substituting B gave B on all.
A [fresh Astropy process](reconstruct.py) on Linux x86-64 also reproduced
**all three** from their respective saved conversions, including the
Apple output. See [numbers and hashes](differences.json).

On x86-64 we set `NPY_DISABLE_CPU_FEATURES=X86_V4,AVX512_ICL,AVX512_SPR`
in separate processes and recorded [NumPy's active implementation](https://numpy.org/doc/stable/reference/generated/numpy.lib.introspect.opt_func_info.html).
The setting affects the process. The within-process substitution
isolates the exposure-to-flux step. An [earlier build and download](../doctor_check/DOWNLOADS.md)
of the same Astropy 8 preview wheel produced B and A on different
Linux x86-64 workers. Their active instructions were not recorded.
The new experiment shows a sufficient mechanism for those outputs.

## Would a cutoff change the list?

The following check was added after comparing the scores. Our detector
does not apply a score cutoff. For someone applying one downstream,
78 of 238 scores vary among the three files. A cut at
`184.73946298387088` includes parent 220885 in B and C, but misses
the value `184.73946298386983` in A. It ranks 16th in all three.

For a rule `score >= cut`, write `lo` and `hi` for the smallest and
largest observed scores of one object. All implementations agree
when `cut <= lo` or `cut > hi`. Exactly the interval `(lo, hi]`
can split the decision. The [calculation](scores.py) counts
representable binary64 values in that interval using the integer
encodings of positive finite doubles, which increase with the score.
The [tests](../../../tests/test_wise_platform_results.py) also step
through every such value.

No two candidates' score ranges overlap. Even choosing a different
observed system for each candidate leaves **all 238 ranks unchanged**.
The union of the sensitive intervals contains **295 binary64 cuts**.
This count gives no probability of a change. These guarantees
apply only to the observed numbers.
Other sources or measurements closer to a decision boundary could
change the fitted blocks themselves.

## Verify the records

Use a fresh interpreter for the first command. It verifies the archived
conversions, reconstructs the fluxes and errors, and checks all three
fits and files without importing Rastropy. The second checks the
[hosted run](https://github.com/BowangLan/rastropy/actions/runs/50779383460),
wheel identities, all archived outputs and every rank. All commands
below work offline with the locked environment.

```sh
uv run --locked --no-sync python -B -m docs.benchmarks.wise_platform.reconstruct --check
uv run --locked --no-sync python -B -m docs.benchmarks.wise_platform.scores --check
uv run --locked --no-sync python -m pytest -q tests/test_wise_platform*.py tests/test_wise_visits.py
```

For a new platform run see the [launcher](measure.sh) and
[workflow](../../../.github/workflows/wise-platform.yml). The
[measured change in run time](../infrared_survey/README.md) belongs
to the separate FITS-to-CSV study. This diagnostic measured agreement.
