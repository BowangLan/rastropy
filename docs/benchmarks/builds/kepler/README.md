# Measured Kepler source files

The [Gaussian segmentation](../../development293/README.md) and
[FITS column](../../development294/README.md) experiments used
the same Rust solver and Python dispatcher. Both predate short
Gaussian series support. These are byte-for-byte copies of the
files that have since changed, including the separate extension
registration files for each build. The original manifests, input
digests, measurements, solver proofs and chart data are unchanged.

Run both offline verifiers even from a shallow clone. Each compares
all source hashes in the corresponding manifest with the frozen
files or the unchanged files in the checkout. Both builds share the
[lockfile](../5efe330/Cargo.lock.txt).
[Boundary qualification](../../development293/qualify.py) exercises
the installed implementation separately. It uses public model calls
through two million samples. At two million and one, only the
Rastropy fit guard runs to avoid a quadratic reference fit.

```sh
for study in development293 development294
do
    uv run --locked --no-sync python -B "docs/benchmarks/$study/verify.py"
done
uv run --locked --no-sync python -B docs/benchmarks/development293/qualify.py
```

With the measured commits in local Git history, independently check the
files against the two original trees.

```sh
f=docs/benchmarks/builds/kepler
for rev in d62c430e 8e097432
do
    git show "$rev:rust/src/measure_blocks.rs" | cmp - "$f/measure_blocks.rs.txt"
    git show "$rev:src/rastropy/stats/_events.py" | cmp - "$f/_events.py.txt"
    git show "$rev:rust/src/lib.rs" | cmp - "$f/lib-$rev.rs.txt"
done
git show 8e097432:src/rastropy/_fits_image.py | cmp - "$f/_fits_image.py.txt"
```
