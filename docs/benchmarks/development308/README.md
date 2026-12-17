# First and repeat matches on ZTF DR24

[Protocol](METHOD.md) · [Paired timings](REPORT.md) · [Interactive results](results.html) ·
[Correctness obligations](PROOF.md) · [Usage](../../sky-search.md#first-match-on-large-catalogs)

The [previous profile](../development307/profile.json) attributed about
94% of time in three complete large calls to constructing catalogues,
finding neighbours and selecting pairs. This study keeps those steps,
the one-arcsecond selection, matched identifiers and median offsets.
The new component is the first nearest-neighbour query.

## Reading the results

[The public run](https://github.com/BowangLan/rastropy/actions/runs/50163862448)
tested [f415772](https://github.com/BowangLan/rastropy/commit/f415772875c013cda715fa683ffda30f2cdf3a80)
against two stock workers and `a02e27e`. In all three sizes Astropy
still constructs and stores a genuine SciPy KDTree. Rust builds
temporary boxes over a copy of its entries. It discards the extra
index on return. Small catalogues, subsequent lookups and ambiguous
rows keep their respective reference paths.

The complete workflow ran **1.446×, 1.511× and 1.481×** as fast
as stock from medium through super. The super cut fell from a median
of 2.536 seconds to 1.713 seconds. Its 95% paired interval was
1.473–1.493×. Against the previous build the corresponding complete
ratios were 1.490×, 1.452× and 1.554×.

The fresh-tree comparison on prepared coordinates cleared the
prespecified rule at every size. None of the cached comparisons against
stock cleared it. The unrounded medium cached ratio was 1.04971×.
The medium and super cached comparisons against the previous build
also show gains despite both routing through SciPy. This limits causal
attribution of the whole improvement to the Rust search alone.

The maximum observed worker peak on the super cut was 992.7 MiB
on the new build and 989.7 MiB on stock. These are cumulative maxima
including setup and checks. Subtracting them does not measure the
private index's allocation.

The sizes are overlapping subsets of the same survey. No additional
project vote or population estimate follows. The full-workflow target
remains open in the [ten-project selection](../../workflow-mix.md).

## Independent checks

The traced warmup measured the number of queries passed to SciPy.
Both fresh cases agreed on each size. Every cached query still went
through SciPy.

| Size | g-band queries | Resolved by Rust | Sent to SciPy for ambiguity |
|---|---:|---:|---:|
| Medium | 39,585 | 39,584 | 1 |
| Large | 405,661 | 405,534 | 127 |
| Super | 1,755,069 | 1,753,653 | 1,416 |

The [verifier](verify.py) checks all 740 public calls, including the
warmup observations, and rejects 14 deliberately corrupted records per
size. It checks source hashes, paired order, complete batches, timings,
peak memory, tree data and indices, within-host stock equality and
recomputed chart values. The public measurements and a second
[39-call local replay](local.json) agree on each full tree fingerprint.
All recorded scientific products reproduce the earlier stock data,
allowing the [known stock separation profiles](../development307/PROOF.md)
only between hosts. No candidate gets a relaxed comparison with its
own stock process.

A separate [medium rehearsal](rehearsal/medium.json) took place locally
with staged sources before the public run. Its Git revision field
records the parent `a02e27e`. All 22 source hashes match `f415772`.
It used an editable release build. In each case the stock/control
interval extended beyond the allowed stability band. All 476 calls remain
available with no speed verdict or pooling into the public study.

The [boundary checks](qualification.json) cover five real public API
calls per implementation on synthetic equatorial rings. The separate
exhaustive lattice checks exact arithmetic and tie dispatch within a
leaf. The [proof note](PROOF.md) distinguishes solver results,
implementation assumptions and empirical evidence.

## Reproduce

Use Linux x86-64 with a full clone, uv, Rust, a C compiler and Node.js.

```sh
uv sync --locked --python 3.12.16 --extra benchmark-data
uv run --locked --no-sync maturin develop --release --locked
export PYTHONPATH="$PWD/src:$PWD"
study=docs/benchmarks/development308
uv run --locked --no-sync python -B "$study/verify.py" --git
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
node "$study/check_chart.mjs"
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked --no-sync python -B "$study/qualify.py" --large
uv run --locked --no-sync python -m pytest -q tests/test_nearest.py tests/test_sky_match.py
uv run --locked --no-sync --with photutils==3.1.1 --with matplotlib==3.11.2 python -B docs/benchmarks/development307/upstream.py
```

The upstream command compares nine installed suites with and without
the geometry scope. It supplies general integration coverage. The
large fresh-query path is exercised separately by the boundary checks,
differential tests and observed catalogue runs.

Follow [the protocol](METHOD.md) to measure independently. Pass
`--records "$out/records"` to both `verify.py` and `analysis.py` for
fresh data. The verifier flags new reference profiles for investigation.
To collect the three local traces, use the [same commands as the
offset study](../development307/README.md#independent-runs) with the
study path set to `docs/benchmarks/development308`. After the loop use
`python -B "$study/verify.py" --collect "$traces"`. Output fingerprints
do not recover live state or independently certify elapsed time.
