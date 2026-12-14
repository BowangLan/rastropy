# What the photon comparisons establish

The [native change](https://github.com/BowangLan/rastropy/commit/77f13d69abe88e9a1dbdfc379fed429c2a23c3ac)
and [benchmark](https://github.com/BowangLan/rastropy/commit/bacd6728579d91e1f166dc0ad8a14ece41888bf3)
ran on Linux x86-64 with CPython 3.12.16, Astropy 7.2.4 and NumPy 2.5.5.
All timed candidates loaded the installed release extension with SHA-256
`bce9f39687de65020f55f4de3d4b26410aa3922c41a3b4343f6c2b6fb32f782b`.
The editable extension was byte-identical. Other builds can have different
digests. These checks overlap and should not be added into one test count.

| Check | Evidence |
|---|---|
| [Native recurrence](../../../rust/src/event_blocks.rs) | All 245 Rust tests passed, including comparisons against an unpruned recurrence. See [assumptions and limits](PROOF.md). |
| [Public API](../../../tests/test_event_blocks.py) | 129 passed including scoped and direct imports, exact edges, signed zero changes in counts, failure messages, warning multiplicity, duplicate times, scope exit and original class ownership. Part of 764 focused passes on the wheel. |
| [Benchmark controls](../../../tests/test_photon_blocks_benchmark.py) | 22 passed including injected corruption of output, timing, dispatch, inputs, runtime and schedule. |
| [Astropy tests](upstream.json) | 33 passed in each of two processes. Matched normalized test events from the installed stats Bayesian Blocks and histogram modules and visualization histogram tests. |
| [Gammapy](crab.json) | Four H.E.S.S. event lists matched including the rendered figures. Eight Rust dispatches in the candidate. |
| [Fermi worker records](raw/photons.jsonl) | 18 gate and 162 timing records checked against their stock gate results. Separately ran 60 smoke workers. |
| [Benchmark revision CI](https://github.com/BowangLan/rastropy/actions/runs/49362274746) | Python 3.11, 3.12 and 3.13 passed. The main 3.12 suite passed 21,056 tests with 992 skips and 389 passing subtests. |
| [API inventory](../../../checks/public_api/README.md) | Both modes matched on all 260 examples. Three automatic cases recorded Rust dispatches locally. Optional CCDProc tests passed 378 cases separately. |
| Packaging and compatibility | Verified 157 files in the source distribution. The statistics qualification suite passed 982 tests with six warnings on the new extension and local math library. |

The complete local wheel run at the benchmark revision had 22,069
passes, 389 passing subtests, 11 warnings and two skips for the CCDProc
modules exercised separately. It included Lightkurve and the offline
Kepler file. The [follow-up revision](https://github.com/BowangLan/rastropy/actions/runs/49366809683)
added 12 passing measurement checks. Its main CI run passed 21,068
tests with 992 skips and 389 passing subtests. CI recorded two Rust
dispatching examples in the 260-name automatic suite. The Git install
in a fresh uv project reproduced the documented example with two Rust
dispatches and 6,000 events.

## Crab event lists

The [downstream script](crab.py) reads four checksummed public
[H.E.S.S. DL3 DR1 observations](https://github.com/gammapy/gammapy-data/tree/ee0df6ec99ae854b4f6ced884574782103e0d7b5/hess-dl3-dr1)
with Gammapy 2.2. They contain 30,129 events in total. For each observation,
compute adaptive TeV edges in Astropy, supply them to `EventList.plot_energy`
and plot elapsed seconds with `astropy.visualization.hist(bins="blocks")`.
The two fresh processes compare digests of time and energy inputs before
and after plotting, both sets of edges, time counts, number of plotted
time bins, warnings and the RGBA bytes of each canvas. Pixel equality is
specific to the local Matplotlib 3.11.2 Agg renderer, fonts and platform.
Adaptive energy bins are supplied explicitly. This check makes no claim
about the default energy bins or a complete Crab spectral fit.

## Tests beyond the timed unbinned range

[Large partitions](scale.json) use the same file prefix selection, time
gap removal and energy units as the [timed study](METHOD.md). Both sizes,
1,048,576 and 2,000,000 events, are unbinned. Repeated measured energies
share one cell with their exact multiplicity. [The script](scale.py)
preflights the native search to avoid an accidental quadratic fallback.
It then exercises the original Astropy alias under the scope and requires
Rust dispatch, unchanged input bytes, exact cell membership, matching
counts and conservation of every event.

Three checks address different failure modes.

1. **Single edits.** On all unique coordinates, recompute every possible
   insertion, deletion and move of one boundary between fixed neighbors
   using Astropy's `Events.fitness`. For each edit require that the change
   in penalized score is nonpositive, with no tolerance. This can catch
   a misplaced cut but cannot exclude coordinated changes.
2. **Multiple edits on a grid.** Add each selected boundary to a regular
   subsample of at most 8,192 other coordinates. Run an unpruned dynamic
   program with Astropy's fitness, full counts, original block lengths and
   original penalty on this grid. Require the identical sequence of cuts.
   Deliberately damaged tiny examples exercise rejection. Changes needing
   several omitted coordinates can escape both of these checks.
3. **Separate full-grid search.** [A standalone Rust program](pelt.rs)
   considers all possible cut coordinates using the
   [PELT inequality](https://arxiv.org/abs/1101.1438).
   The [driver](verify_grid.py) does not import Rastropy. It derives
   multiplicities from the file with NumPy, gets the penalty from
   Astropy and sends only that penalty, the length array and cumulative
   counts to the executable. It compares the SHA-256 of every recovered
   edge array with stock outputs at 2,048, 8,192 and 32,768 events, then
   with the large scoped outputs. All six direct Astropy checks and
   all four large comparisons matched. The standalone test compares
   every predecessor with all pruning disabled on 60 generated series
   at five penalties each.

| Search | Input events | Unique coordinates | Blocks | Segments evaluated | Edge digest |
|---|---:|---:|---:|---:|---|
| [Arrival times](grid-arrival.json) | 1,048,576 | 1,048,576 | 365 | 4,881,331,739 | matched |
| [Arrival times](grid-arrival.json) | 2,000,000 | 2,000,000 | 696 | 9,889,637,081 | matched |
| [Energy](grid-spectrum.json) | 1,048,576 | 1,035,593 | 87 | 24,989,649,735 | matched |
| [Energy](grid-spectrum.json) | 2,000,000 | 1,952,916 | 117 | 87,873,300,247 | matched |

To see why the third check works in exact arithmetic, write F(i,k) for
unpenalized fitness and B(i) for the optimal penalized prefix score.
Splitting cannot hurt unpenalized fitness, since the two pieces could
use the old rate. Therefore F(i,k) ≤ F(i,j) + F(j,k). Once
B(i) + F(i,j) < B(j), starting the final segment at j strictly beats
starting at i for every k > j. The checker discards only with more
than 1e−5 slack on that comparison. It has no rate bounds or root
calculations. This margin is empirical. The checker shares binary64
arithmetic, a system logarithm and the objective with the production
search. This is a cross-check of the full optimization with a different
pruning algorithm. Neither the million-event direct Astropy comparison
nor a formal floating-point proof has been completed. There are no
million-event unbinned speed ratios.

## Reproduction

After [installation](METHOD.md), the following commands need no photon
downloads to audit the published timing journal. Use the publication
revision for checksum verification. Node checks all four chart controls,
the data and plot coordinates.

```sh
study=docs/benchmarks/development261
sha256sum -c "$study/SHA256SUMS"
uv run --locked --no-sync python -m benchmarks.photon_blocks audit --output "$study/raw/photons.jsonl" | cmp - "$study/summary.json"
uv run --locked --no-sync python "$study/publish.py" --check
node "$study/check_chart.mjs"
uv run --locked --no-sync python -m pytest -q tests/test_event_blocks.py tests/test_photon_blocks_benchmark.py
```

With the pinned Fermi file from [the method](METHOD.md), run the untimed
checks separately from performance measurements. The standalone searches
can take many minutes. The fast path for two million rows needs the precise
[native profile](../../robust-statistics.md#bayesian-blocks-contract).

```sh
uv run --locked --no-sync python "$study/scale.py" benchmark-results/inputs > benchmark-results/scale.json
cmp "$study/scale.json" benchmark-results/scale.json
rustc -O --edition=2021 --test "$study/pelt.rs" -o benchmark-results/test-pelt
benchmark-results/test-pelt
rustc -O --edition=2021 "$study/pelt.rs" -o benchmark-results/pelt
for case in arrival spectrum; do
  uv run --locked --no-sync python "$study/verify_grid.py" benchmark-results/pelt "$case" --scale benchmark-results/scale.json > "benchmark-results/grid-$case.json"
  cmp "$study/grid-$case.json" "benchmark-results/grid-$case.json"
done
```

The plotting checks require additional dependencies. The fetch step
downloads and verifies H.E.S.S. files if absent. Compare the two local
processes to avoid treating a platform change as a rendering regression.

```sh
export MPLBACKEND=Agg
uv run --locked --no-sync python "$study/crab.py" fetch benchmark-results/crab
for mode in A C; do
  uv run --locked --no-sync --with matplotlib==3.10.9 --with numpy==2.5.5 python "$study/upstream.py" "$mode" "benchmark-results/upstream-$mode.json"
  uv run --locked --no-sync --with gammapy==2.2 --with numpy==2.5.5 --with matplotlib==3.11.2 --with regions==0.13 python "$study/crab.py" "$mode" benchmark-results/crab > "benchmark-results/crab-$mode.json"
done
cmp benchmark-results/upstream-A.json benchmark-results/upstream-C.json
cmp benchmark-results/crab-A.json benchmark-results/crab-C.json
```
