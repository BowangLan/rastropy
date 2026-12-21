# Checking a shorter eclipse search

Follow [the study plan](METHOD.md) and [numerical argument](PROOF.md).
The [solver](../../../examples/short_eclipse_search.py) needs only
NumPy and the ordinary Astropy calls for the reference. This larger
verification uses both the installed wheel and the same Astropy without
the acceleration scope.

## Reproduce a check

Use a clean checkout on Linux x86-64, uv 0.13.13 and a new directory
for each invocation. The [driver](measure.sh) installs the versions in
`uv.lock` and the [Python 3.12 wheel from this build](https://github.com/BowangLan/rastropy/actions/runs/50816242641/job/156826855460).
Supply the path to the extracted wheel as the final argument to use a
local copy. The script verifies its SHA-256 before installation.
Without that argument it expects the same file on the release page.
The [workflow](../../../.github/workflows/short-eclipses.yml) can use
the original [build archive](https://github.com/BowangLan/rastropy/actions/runs/50816242641/artifacts/17446000384)
while the other platforms are still being verified.

```sh
bash docs/benchmarks/half_orbit/measure.sh /tmp/limit-known known 0 practice
bash docs/benchmarks/half_orbit/measure.sh /tmp/limit-field field 0 practice
```

The first rehearsal compresses the first binary's observing baseline
to six days. The second uses a fixture. Neither contributes to the
scientific results. For all systems replace `practice` with `full` and
use job numbers 0–4 for `known` and 0–7 for `field`. The field run also
needs the complete original SNR records and their checksum index.
Allow several GiB of RAM and several hours for a full job. The record
includes verification work and repeated reference calls. It does not
measure the speed of a single search.

## What gets compared?

* The installed wheel and 179 payload files must match the registered
  build. The [driver](run.py) also checks the original stack, one CPU,
  plan order, assigned shard, source files and binding restoration.
* The [call checker](calls.py) examines all eight arrays, input and
  model state, ordering, execution path, companion fields on valid
  rows, object layout, memory sharing, warnings and the mask. It keeps
  no-fit positions visible and normalizes undefined companion values
  to minus infinity on private copies for digest comparison.
* On known stars, [both calculations](search.py) use every stored period
  with both error choices and both objectives. The direct calculation
  reuses the verified original results wherever all durations are allowed.
  Every changed group gets two fresh calls, stock and scoped. The subset
  calculation only refits periods that could still win. Require agreement
  on the score, first index and every tied index. Check all tied masks
  directly with Astropy. The small refits may fall back to Astropy.
* The first four development checks used the short-period band of
  J1637+4917, including both scores and both error choices. They followed
  the [frozen plan](https://github.com/BowangLan/rastropy/tree/981e0086847a633950d561d40d0a2aa6a98dfa14).
  They exercised the full and subset calculations before adding the
  per-tie transcript. They contribute no additional stars or timings.
* For field cases, when the previous first band maximum fits the width
  limit, check that exact period with the new widths. Otherwise reconstruct
  the original arrays and refit the potentially competitive subset. This
  verifies the first maximum without materializing every restricted output.
  The ineligible case is retained with no fitted bands.

The [finite tests](../../../tests/test_eclipse_width_certificate.py)
include every sequence of four ordered score pairs on the lattice
`{−∞, 0, 1, 2}` with restricted score at most the original. There are
ten choices at each position and 10,000 sequences. Ties at the largest
finite value must agree, including the first index. An all-missing
answer is distinct from a zero score.
