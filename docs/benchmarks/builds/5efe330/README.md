# Build inputs before the ensemble worker pool

The lockfile in [this measured revision](https://github.com/BowangLan/rastropy/commit/faf0fbbb1fb3a4ceb55d6fd20f3c041a046992d9)
is identical to the one in ten measured revisions across studies
278–281, 283 and 292–294. Study 292 also records the manifest and build script. These
snapshots let offline checks compare recorded hashes against actual
file contents after the addition of Rayon. Only historical records
use these copies. The measurement drivers still hash the live build
files. The original observations and timing reports are unchanged.

Verify the snapshots in a checkout with history.

```sh
d=docs/benchmarks/builds/5efe330
for r in aefabb7a 3095f1d 1829c0e a502f2a f98796e5 0d744027 58446a60 faf0fbbb d62c430e 8e097432
do
    git show "$r:Cargo.lock" | cmp - "$d/Cargo.lock.txt"
done
for r in 58446a60 faf0fbbb
do
    git show "$r:Cargo.toml" | cmp - "$d/Cargo.toml.txt"
    git show "$r:build.rs" | cmp - "$d/build.rs.txt"
done
```
