# Find expensive Astropy calls in an existing script

On Linux x86-64, Linux ARM64 and Apple Silicon you can
[try the profiler without a compiler](wheels.md#try-it-once), including in a temporary
environment. In an existing project, install Rastropy alongside
the dependencies your script uses.

Run a trusted script **once**, in its normal working directory. Use the
same arguments as with Python. This performs the script's usual file
writes and other side effects. Leave the Astropy imports in place.

```sh
uv run rastropy doctor
uv run rastropy profile analysis.py
```

The report goes to standard error. Standard output belongs to the
script. For a new JSON file, put `--json profile.json` before the
script name. Use `python -m rastropy` in place of `rastropy` if the
console command is outside your PATH.

The table shows how many times each operation ran and two times in
milliseconds. **Total** includes everything it called. **Self** counts
just the function body. Never add up the total column. For example, a
`bayesian_blocks` call includes the corresponding `FitnessFunc.fit`
call. Profiling itself costs time, especially for small Python calls.
Use this table to decide what to try. Use the separate unprofiled
comparison below to measure a speedup.

## Verify the installed build

On the current [preview wheels](wheels.md) or a source build, try a
calculation without downloading photometry or running your script.
From your uv project directory use

```sh
uv run rastropy doctor --probe
uv run rastropy doctor --probe --json
```

The command shows the edition, required time-series reference and
SHA-256 of the installed native library. Compare that digest with the
`native_sha256` field in a script benchmark or in the `runtime` section
of a profile. For the [preview checksums](benchmarks/demo_local/v2/records.json)
look for the `native` field. It identifies the Rust binary on disk. The full wheel
has its own checksum and also contains Python code. An unreadable
extension reports `null` in JSON. Earlier wheels without `--probe`
support `rastropy doctor` for basic runtime checks.

| Probe | Expected route | What it checks |
|---|---|---|
| 128 measurements | Rust | Bayesian Blocks edges for fluxes with different uncertainties |
| Ten events | Astropy | Fewer than the 32 events required for Rust |
| 65 trial periods | Rust | Unweighted likelihood search |
| Same grid with reported errors | Rust | Depth signal-to-noise search |
| Seven periods | Astropy | Fewer than the eight trial periods required for Rust |

Each example runs first with Astropy and then with a scope on fresh
arrays. The [checks](../src/rastropy/_probe.py) compare exact output
bytes, array types and layout, input state and binding restoration.
They require an observed route and check the reason for each fallback.
The two short inputs exercise deliberate delegation. These are small
installation tests. They cannot tell you which inputs in a survey will
reach Rust or how much time you will save.

| Exit code with `--probe` | Meaning |
|---:|---|
| 0 | All five results, bindings and expected routes passed. |
| 1 | A comparison failed, a warning or exception occurred, or the recorded dispatch was missing or inconsistent. |
| 2 | The command arguments were invalid. |
| 3 | The answers matched but a required route was unavailable. Check `issues` and the individual `reason` fields. |

For example, `RASTROPY_DISABLE_ACCELERATION=1 uv run rastropy doctor --probe`
should exit with 3. The Bayesian Blocks scope stays inactive and Astropy
handles the searches. Omitting `--probe` keeps the original behavior.
It reports runtime conditions without executing any example.
To check actual observations, use
[`--explain` on your script](scripts.md#why-did-astropy-handle-this-call).

## Compare two calls locally

The [latest preview wheels](wheels.md) include the light curve for
one eclipsing binary. From a uv project with Rastropy installed,
run the following with a **new** output directory.

```sh
uv run rastropy demo --out my-times
uv run rastropy demo --check my-times
```

Open `my-times/compare.html`. The chart shows actual times, the
implementation that ran and the repeat checks. A noisy measurement
keeps the two times and withholds the ratio. A fallback lists the
reason and records no timing for that method. The first command exits
3 on fallback. The second can still succeed if the record, local
answers and chart agree. See [what the replay checks](benchmarks/demo_local/README.md#timing-and-verification).

## Try it on public ZTF observations

This example works offline from a [source checkout](../README.md#install-with-uv)
after installation. It reads [20,879 observations](benchmarks/keller_sample/epochs.csv)
of [33 published binaries](benchmarks/keller_sample/METHOD.md). It fits
a separate model for each star and filter and saves every boundary in
heliocentric Julian days. Use **new** output filenames.

```sh
epochs="$PWD/docs/benchmarks/keller_sample/epochs.csv"
uv run rastropy profile examples/ztf_blocks.py "$epochs" original.csv
uv run rastropy profile --scope bayesian-blocks examples/ztf_blocks.py "$epochs" fast.csv
cmp original.csv fast.csv
```

The first run identifies `stats.bayesian_blocks`. The second enables
one suggested scope before the [unmodified script](../examples/ztf_blocks.py)
loads Astropy. The measured setup reports these decisions.

| Light curves | Backend | Why |
| ---: | --- | --- |
| 82 | Rust | Gaussian measurements with supported errors |
| 2 | Astropy | One observation in that filter. The solver needs at least two |

Both produce **3,346 boundary values** and the same CSV bytes.
Each singleton contributes just its timestamp. Magnitude uncertainties
are treated as independent Gaussian errors. This exercise compares the
software, and a fitted boundary alone does not identify an eclipse.
See the [period search](benchmarks/eclipse_grid/README.md) for the
separate test of eclipse recovery.

The [recorded comparison](benchmarks/adoption/README.md) shows the
complete run including startup, imports and CSV processing. The two
Astropy repeats varied too much to support a stable speedup estimate.

![Median process times across 12 paired rounds. Astropy 4.129 s, Rastropy 0.855 s and the Astropy repeat 4.080 s. Speedup withheld because the repeat interval was too wide.](benchmarks/adoption/comparison.svg)

## Measure a repeatable script

Use `--compare` **only if the script is safe to run repeatedly**.
It runs up to **22 times by default**. Each run has its own empty
working directory. Pass absolute input paths and relative output names.
It does not isolate the network, absolute file writes, user caches,
databases or external services. The harness removes temporary science
outputs after comparison. Keep a separate copy of your analysis.

```sh
uv run rastropy profile --compare my-comparison \
  examples/ztf_blocks.py "$epochs" edges.csv
uv run python -m rastropy.benchmark --check my-comparison
```

Open `my-comparison/compare.html`. It contains the initial profile,
the warmup decisions and a timing chart. The folder also contains a
standalone SVG and the raw measurements in `report.json`.

1. A single unscoped profile identifies the most expensive Astropy
   call with a known scope. Its **inclusive** time determines the
   suggested scope. Specify `--scope NAME` to override it or give
   several scopes. If no scope matches and none was specified, the
   command stops after the first execution. If the initial run already
   recorded Rastropy decisions, it cannot serve as the stock baseline.
2. The comparison runs Astropy twice and an accelerated candidate
   once for warmup, with a detailed audit on the candidate. All four
   runs must agree on observable outputs. The profile and warmups
   stay out of the timed results.
3. Six rounds then cover all six orders of the same three arms, in
   separate fresh processes without the profiler or audit. Each
   launch must produce matching stdout, stderr and file contents.
   Every clock includes startup, imports and shutdown. Use
   `--rounds 12` for two balanced blocks, `--timeout` to change the
   default 600-second limit per process or `--threads` to adjust the
   numerical library thread limits from one.
4. [Report checks](script-benchmark.md#how-to-read-the-chart) withhold
   speedup claims for unstable stock repeats or missing evidence of
   Rust execution. A report covers the tested program, inputs and
   runtime. Output digests cannot prove correctness on other data.

## What the profiler can see

The [scope map](../src/rastropy/_profile.py) recognizes Python
functions in the installed Astropy tree by source file and qualified
code name. It follows the main thread's `cProfile` call graph from
the script, omitting import machinery and module setup. Each function's
statistics combine all its calls, including calls from other contexts.
The report lists the ten costliest identified functions and the largest
match per additional scope. A partial list is intentional. Native
functions, dynamically generated wrappers, indirect callbacks, worker
threads and subprocesses can go unrecognized. A suggested scope is
a hypothesis. Its checks can still decline.

`rastropy doctor --json` reports installed versions and common
time-series checks. It does not run the script or test scientific inputs.
For individual calls, keep the scope and add
[`--explain`](scripts.md#why-did-astropy-handle-this-call) to the
single-run launcher, or use `profile --scope NAME`. A selected scope
can affect import order and startup. See the
[script limitations](scripts.md) and
[subprocess tests](../tests/test_profile_script.py).

Profiles omit script arguments, source text and measurements. A saved
benchmark also includes the script basename, content digests, versions
and system details. Inspect reports before sharing. Exceptions may
themselves print paths or input values on standard error.
