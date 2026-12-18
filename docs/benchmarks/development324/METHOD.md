# Comparing SkyCoord construction before and after removing a copy

The question is how much time and memory a Python list of target positions
costs when converted to a padded Unicode array before parsing. The new
build reads the strings directly and reuses the argument tuple for the
same unit-cache lookups. This compares the two changes together.

## Inputs and clocks

Use the unchanged [ZTF DR24 worker](../development323/worker.py), the same
[shard, target-list preparation and timers](../development323/METHOD.md) and
the previous [Rastropy checkout](https://github.com/BowangLan/rastropy/commit/1dc442a798b26817f370bb1b00c931adf617a2bf).
Build both checkouts in release mode with the same locked uv environment
and toolchain. Reject identical native hashes and check which extension
each accelerated worker loaded. The worker uses its existing current role
for each accelerated visit. The driver selects the implementation via
the import path before launching that interpreter.

The inner wall clock times the original Astropy SkyCoord call inside
an active scope. The outer clock includes local text input, scope overhead,
the same constructor, transformation to Galactic coordinates and output.
The clocks overlap. Prepare the text in a separate process so the large
Parquet allocation stays out of the launcher. The peak RSS figures include
startup, imports, warm-up and result checks. They measure a running Python
process, not just the arrays.

## Five visits per round

1. Original Astropy reading coordinate strings.
2. An independent copy of the same Astropy job.
3. The previous Rastropy build with padded Unicode storage.
4. The new Rastropy build reading Python strings directly.
5. NumPy reading two numeric columns and stock Astropy doing the conversion.

Every visit uses a fresh interpreter pinned to one CPU. Prime each with
256 unrelated positions. The initial five visits trace the accelerated
calls and are excluded from estimates. Then run 20 rounds at 8,192 rows
and 10 each at 65,536 and 262,144. Shuffle each block of 10 orders with
seed 3242026. Rotate the order 0,1,4,2,3 through all five labels and
include the reverse of each. Every arm occupies every slot twice per block,
and every ordered pair appears twice in adjacent slots. Retain every
timed visit. Fail on an output, exception, warning, scope or dispatch
discrepancy. Require matching angle and output file digests across all
five visits and all rounds on each host.

Show medians of the wall and process clocks in milliseconds. Divide
times within each round before taking the median ratio. Use the central
95% interval from 10,000 bootstrap resamples of complete rounds, with
seed 3242026. Show a speedup only if the stock/repeat interval lies wholly
inside 0.95–1.05. A 100× result requires its lower endpoint to reach 100.
To claim improvement over the earlier build, also require its paired
ratio interval to lie above one. Each size runs on a separate host.
These cases add no weight to the ten-project comparison.

## Replay

The [workflow](../../../.github/workflows/ztf-sequences.yml) includes the
download, input hash, build commands and runtime settings. Its driver
takes the local shard, tier, previous checkout with its compiled extension
and output JSON path. Use a clean checkout containing the measured code
when replaying an archived run.
