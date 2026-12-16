# Stock sensitivity and dependency replays

These are untimed checks. They have no role in selecting runs or in
the speed decisions in the [timing protocol](METHOD.md).

## Installed package

[profiles.sh](profiles.sh) runs [the example](../../../examples/lens_posterior.py)
on the three unthinned files under each of four dependency combinations.
For lenstronomy 1.14.1 only, [the driver](profiles.py) substitutes
`log_likelihood` for `logLikelihood` at the example's single call site.
The original 1.14.0 example is unchanged. Neither class acquires an alias.
Use a fresh process per arm per combination. Require exact complete grid
bytes within each pair, no warnings, binding restoration, a release build
in the accelerated process and one native preparation plus 31 native
reuses per lens. The stock process must never import Rastropy.

The local [record](profiles.json) used the
[public installation](https://github.com/BowangLan/rastropy/commit/3df8707615288b7e0acf9a3752d17906d98b49b2)
with CPython 3.12.16, Astropy 7.2.4 and one logical CPU. Both
lenstronomy 1.14.0 and 1.14.1 ran with NumPy 2.4.6 / SciPy 1.17.1
and NumPy 2.5.5 / SciPy 1.18.1. All 12 stock and accelerated pairs
agreed. The same three output digests recurred across the four local
profiles. The public timing jobs had different stock log densities.
Keep the comparison local to each job.

From a checkout, set `chains` to the folder containing the three files
named in [study.py](study.py). Use a fresh uv project and output folder.

```sh
work=$(mktemp -d)
uv init --bare --python 3.12 "$work/env"
uv add --project "$work/env" --python 3.12 \
  "rastropy @ git+https://github.com/BowangLan/rastropy.git@3df8707615288b7e0acf9a3752d17906d98b49b2" \
  "astropy==7.2.4" "numpy==2.5.5" "scipy==1.18.1" "lenstronomy==1.14.1"
cpu=$(python3 -c 'import os; print(min(os.sched_getaffinity(0)))')
taskset -c "$cpu" bash docs/benchmarks/development289/profiles.sh \
  "$work/env" "$chains" "$work/runs" > "$work/profiles.json"
```

## Independent stock-only probe

Run `bash docs/benchmarks/development289/dispatch.sh "$(mktemp -d)"`
on Linux x86-64 with x86-64-v3 or higher. The script downloads the
same three samples, checks their hashes and uses the original locked
1.14.0 dependencies. No Rastropy installation is needed.

Use the [same library initialization](../development281/blas_probe.py)
as the [prior notebook comparison](../development281/BLAS.md).
On two public runners and one local machine, run every distinct
combination available on that host. For each three-digit key in
[dispatch.py](dispatch.py), 0 means default. A 1 selects Haswell for
NumPy OpenBLAS, Haswell for SciPy OpenBLAS or reduced NumPy CPU
dispatch, respectively. Skip redundant combinations. Check loaded
core names, library digests and active features. Run one new process
per setting and only allow restrictions of the detected targets.

Retain all distinct output grids. Repeat the fit in each worker to
record intermediate digests for the Cholesky factor, whitened samples,
whitened queries, density and logarithm. Require the repeat to
reproduce all log densities from the unmodified scan. Compare pairs
that differ in one setting. A reproduction establishes sufficiency
on that host. It cannot recover the actual library choices in earlier
jobs or identify a specific arithmetic instruction.
