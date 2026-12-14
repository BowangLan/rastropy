# Rechecking this build

Use the study archive from the workspace, extracting it in a new directory.
Run these commands from its `rastropy-study255` root. The captured native
identity is specific to the included x86-64 Linux CPython 3.12 wheel.
Build inputs are pinned. Timestamps in a rebuilt archive or a different
compiler and system library stack can change hashes. Treat such a build
as a new experiment. Do not overwrite or silently repin the evidence.

## Audit without replaying the long tutorial

With Python 3.12.16, uv, GNU coreutils and Node installed, restore the
Python environment. Cached environments can add `--offline`. Use standard
Python with assertions enabled. The audit reads the retained archives and
never evaluates downloaded Python or pickle data.

```sh
set -eu
O=docs/benchmarks/development255
(cd "$O" && sha256sum --quiet --check SHA256SUMS)
sha256sum --quiet --check "$O/raw/plan.sha256"
uv sync --locked --python 3.12.16 --extra parquet --no-install-project
uv pip install --no-deps "$O"/*.whl
uv pip check
uv run --locked --no-sync python -B "$O/verify.py" > rechecked.json
cmp "$O/AUDIT.json" rechecked.json
uv run --locked --no-sync python -B "$O/graphs.py" .venv > graphs.json
cmp "$O/raw/graphs.json" graphs.json
python -BS "$O/metrics.py" --check
python -BS "$O/check_chart.py"
uv run --locked --no-sync python -B -m pytest -q "$O/test_verify.py" \
  "$O/test_project_calls.py" tests/test_frame_copy.py tests/test_native_buffers.py
```

The [source manifest](source.json) and [test manifest](tests.json)
describe the complete frozen trees in `sources.tar.gz` and `tests.tar.gz`.
The sdist excludes benchmark drivers. The wheel includes the Python
payloads and shared library checked by the verifier. [Build](dist.sh),
[rebuild](rebuild.sh), [Rust identity staging](qualify.sh), [full suite](complete.sh),
[focused tests](focus.sh), [external consumer](consumer.sh), [upstream](upstream.sh)
and [call-site checks](surface.sh) record the original host procedures.
Several use cached data, separately locked optional consumer environments
and original absolute paths. The release audit reads the recorded evidence
without requiring those paths. The full original test environment, raw H.E.S.S. observations and
third-party distributions are outside the archive. The portable bundle
includes the repository's SDSS DR7 quasar catalogue fixture for the
separate sky-search regression tests. The first clean extraction lacked
this file. [portable.py](portable.py) appends the verified fixture to
the original packer's output without altering the measurement plan.

## Repeat an individual case

Run on Linux with CPU 1 available. The input script downloads the
[seven content-addressed resources](inputs.json) and the pinned Gammapy
wheel, verifying each before use. Read the pinned public tutorial before
executing it. Use an isolated working directory and no credentials.
The astronomy observations have their own H.E.S.S. release terms.
The absolute local Gammapy wheel path is the only substitution in the
two archived uv project files. The lock requires disallowing prereleases.

```sh
D=$(mktemp -d)
python -BS "$O/inputs.py" "$D"
uv sync --project "$D/project" --locked --prerelease disallow --no-install-project
uv pip check --python "$D/project/.venv/bin/python"
uv pip install --no-deps --target "$D/wheel-install" "$O"/*.whl
uv run --locked --no-sync python -B "$O/oracle.py" "$D/input" > "$D/oracle.json"
cmp "$D/oracle.json" "$O/raw/oracle.json"
bash "$O/cutouts.sh" "$D/project" "$D/input" "$D/wheel-install" medium C gate
bash "$O/crab.sh" "$D/project" "$D/input" "$D/wheel-install" "$D/crab-check" C gate
```

A and B run stock. C applies the scope to original Astropy imports.
D uses the local subclass for the cutouts. `gate` captures dispatch
and additional results. `measure` omits dispatch instrumentation.
Use `medium`, `large` or `super` for the three cutout sizes.

## Repeat the entire measurement

Review [design.md](design.md). Allow hours for the serial study.
The controller first checks the frozen gates, build, test evidence
and installed wheel payloads. It refuses to reuse existing timing
directories. The new audit requires the same reference identities,
selected observations and statistical rules. Compare its measurements
as a separate sample. Timing records and raw volatile metadata necessarily
vary. The original plan and check sums bind the recorded study.

```sh
uv run --locked --no-sync env -u VIRTUAL_ENV .venv/bin/python -B "$O/run.py" "$D" "$D/results"
uv run --locked --no-sync python -B "$O/verify.py" --folder "$D/results" > "$D/replay.json"
```

## Earlier attempts

An initial Rust fixture used the ID of a different memo when exercising
the keep-alive guard. Another early process assumed the Gammapy statistics
extension was already imported and stopped before executing statements.
A focused test correctly caught that the new dictionary binding needed
classification in the native array inventory. The concurrent full suite
was interrupted and restarted from the beginning with all five array
argument rejections included. [Original diagnostic files](raw/inventory/)
are separate from the frozen gates and timings. None of those runs is a
timing sample.


The [first measurement launch](raw/launch-environment/) stopped after
its first stock worker. The outer uv invocation left VIRTUAL_ENV set
to the repository environment. The nested uv command selected the
correct locked project and warned about the mismatch on stderr.
The empty-stderr requirement rejected the worker. Its archive remains
available and the journal contains zero admitted runs. The replacement
launch explicitly unsets that variable before the controller. It uses
the same frozen manifest, worker code, checks and run order, starting
with fresh directories. No samples were substituted or pooled.
