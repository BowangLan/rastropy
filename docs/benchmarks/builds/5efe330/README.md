# Build inputs before the ensemble worker pool

The lockfile in [this measured revision](https://github.com/BowangLan/rastropy/commit/faf0fbbb1fb3a4ceb55d6fd20f3c041a046992d9)
is identical to the one in ten measured revisions across studies
278–281, 283 and 292–294. Study 292 also records the manifest and build script. These
snapshots let offline checks compare recorded hashes against actual
file contents after the addition of Rayon. Only historical records
use these copies. The measurement drivers still hash the live build
files. The original observations and timing reports are unchanged.

Studies 278, 283 and 292–294 also recorded the root Python lockfile.
Study 292 included the project metadata. Both files here predate the
`timeseries` extra. Archived checks read them from this directory so
they can compare the original bytes in shallow checkouts. Fresh runs
still record the files in the project root. Studies 292–294 also use
the dispatch configuration from before detailed fallback diagnostics.

Verify the snapshots in a checkout with history.

```sh
d=docs/benchmarks/builds/5efe330
for r in aefabb7a 3095f1d 1829c0e a502f2a f98796e5 0d744027 58446a60 faf0fbbb d62c430e 8e097432
do
    git show "${r}:Cargo.lock" | cmp - "$d/Cargo.lock.txt"
done
for r in 58446a60 faf0fbbb
do
    git show "${r}:Cargo.toml" | cmp - "$d/Cargo.toml.txt"
    git show "${r}:build.rs" | cmp - "$d/build.rs.txt"
done
for r in aefabb7a f98796e5 0d744027 58446a60 faf0fbbb d62c430e 8e097432
do
    git show "${r}:uv.lock" | cmp - "$d/uv.lock.txt"
    git show "${r}:pyproject.toml" | cmp - "$d/pyproject.toml.txt"
done
for r in 58446a60 faf0fbbb d62c430e 8e097432
do
    git show "${r}:src/rastropy/_config.py" | cmp - "$d/_config.py.txt"
done
```
