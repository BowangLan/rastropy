# Scheduling comparison before the additional solar arm

Three fresh processes per recipe compare two stock runs and one scoped
run. These are checks, without a timing claim. The original tutorial
stops at the undefined name on line 322. The second pass applies the two
name repairs declared in the runner. The scheduled blocks, constraints,
score arrays, tables, observer caches, displays, warnings and plotted
curves agree in both comparisons. Order within a plot affects its pixels.
In the complete repaired pass four of eight stock rasters agree with the
second stock process, and five candidate rasters match at least one
stock process. Files retain the natural label order and raw RGBA hashes.

Use the runner from the commit that first adds this directory to verify
the archived measurements. It hashes its own source. A later runner with
additional survey arms will have a different identity.

```sh
uv run --locked --no-sync python -m benchmarks.observing audit \
  --output docs/benchmarks/development262/initial --cases original adapted
```
