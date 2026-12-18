# Matched color conversion after imports

The first campaign measured one extra call per process after the
reduction. The current arm had already loaded the rendering scope.
The earlier configuration incurred a first import on that clock.
Keep those observations in the report as diagnostics. Use this
separate experiment for comparisons of the method itself.

Use the same files, locked packages, one logical CPU and original
stock reduction per size. Save its verified first coadd. Start one
private interpreter per arm. Preload the image and initialize the
viridis palette with limits 600 and 800. Import the rendering module
in both accelerated interpreters. Disable cyclic garbage collection.
Each visit makes four calls. Include context setup and exit for every
call. Read all output bytes and release the result between calls,
outside the clock. Verify shape, dtype, storage, warning stream, input
bytes and restored methods. Require the same output hash in all visits
and agreement with the independent post-reduction measurement.

Run unmodified stock, an independent stock repeat, Rust color lookup
and fused Rust normalization and lookup. Use one unscored warmup visit
per arm with dispatch tracing, then six balanced blocks of four rounds.
Keep every round. Average each visit's four elapsed times before forming
paired ratios. Only the 24 rounds contribute to inference. Report median
times and median paired ratios with 10,000 bootstrap draws and the
[original decision thresholds and seed](METHOD.md#decision-rule).
The exact eight-round sensitivity check applies to the initial study.
These method calls earn no project votes. Persistent workers share
machine conditions across rounds. Their results describe warm use.
