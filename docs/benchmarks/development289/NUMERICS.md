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

## What changed

[Runner B](https://github.com/BowangLan/rastropy/actions/runs/49879488268/job/153710929006)
reproduced **both stock results for each lens** on one Xeon 6975P-C.
Its [eight settings](dispatch-b.json) include both the default
`000` and restricted `111` configurations. At `000` both libraries
reported SkylakeX and NumPy enabled targets through AVX512_SPR.
The full grids matched the reference process in each timing job.
At `111` both libraries reported Haswell and NumPy reported X86_V3.
The grids and intermediate digests matched the [local stock
replay](dispatch-local.json) and
[runner A](https://github.com/BowangLan/rastropy/actions/runs/49879488268/job/153710928430).
Those [public](dispatch-a.json) and local workers already had the
restricted defaults, so each contributed just one configuration.
Each OpenBLAS binary had the same digest across all three hosts.

All 32 Hubble constants and both distances for every prediction
agreed byte for byte across all settings. The table compares only
the log densities at `000` and `111` on runner B. Steps are distances
between the binary64 encodings of finite negative values.

| Lens | Values changed out of 32 | Largest absolute change | Maximum steps |
|---|---:|---:|---:|
| J1206 | 25 | 5.3291 × 10⁻¹⁵ | 3 |
| RXJ1131 | 28 | 2.1316 × 10⁻¹⁴ | 12 |
| PG 1115 | 32 | 1.9540 × 10⁻¹⁴ | 11 |

Among pairs differing in one setting, changing the NumPy OpenBLAS
core changed the fitted factor for every lens. Changing the SciPy
OpenBLAS core preserved the factor and changed the transformed samples
and resulting densities in every pair. Restricting NumPy CPU targets
affected only PG 1115 and only with NumPy OpenBLAS set to Haswell.
Both BLAS settings plus the NumPy restriction were needed to recover
all three local grids simultaneously on this runner. These are
stock-only differences. They give no tolerance allowance for a
Rastropy comparison.

The [numerical checker](check_numerics.py) verifies the runtime
combinations, grid bytes, intermediate relationships, installed
dispatch counts and the three differences above. Run from the root
with `PYTHONPATH="$PWD" uv run --locked --no-sync python -B docs/benchmarks/development289/check_numerics.py`.
