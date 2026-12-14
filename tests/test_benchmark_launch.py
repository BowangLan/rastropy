"""Exercise actual interpreter flags; optimized children must not publish parity."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MESSAGE = "benchmark validation requires unoptimized Python"


def launch(code, *, optimization=None, environment=None, argv=()):
    env = os.environ.copy()
    env.pop("PYTHONOPTIMIZE", None)
    if environment is not None:
        env["PYTHONOPTIMIZE"] = environment
    # -I ignores PYTHONOPTIMIZE here, but it can affect children launched later.
    command = [sys.executable, "-I", "-B"]
    if optimization:
        command.append(optimization)
    command.extend(["-c", f"import sys; sys.path.insert(0, {str(ROOT)!r}); " + code, *argv])
    return subprocess.run(command, env=env, text=True, capture_output=True, timeout=30)


@pytest.mark.parametrize("entry", ["run.worker(None)", "run.assert_parity([], [1], 0, 0)"])
@pytest.mark.parametrize("optimization", ["-O", "-OO"])
def test_direct_entries_reject_real_optimized_interpreters(entry, optimization):
    result = launch("from benchmarks import run; " + entry, optimization=optimization)
    assert result.returncode != 0
    assert MESSAGE in result.stderr
    assert result.stdout == ""


@pytest.mark.parametrize("environment", ["", "00", "1", "2", "invalid"])
def test_ignored_environment_is_rejected_before_spawning_children(environment):
    result = launch(
        "from benchmarks import run; run._validation_runtime()", environment=environment
    )
    assert result.returncode != 0
    assert MESSAGE in result.stderr


@pytest.mark.parametrize("optimization,environment", [("-O", None), ("-OO", None), (None, "1")])
def test_cli_rejects_before_creating_output(tmp_path, optimization, environment):
    output = tmp_path / "not-created" / "report.json"
    result = launch(
        "from benchmarks import run; run.main()",
        optimization=optimization,
        environment=environment,
        argv=("--cases", "units", "--tier", "smoke", "--output", str(output)),
    )
    assert result.returncode != 0
    assert MESSAGE in result.stderr
    assert not output.parent.exists()


@pytest.mark.parametrize("environment", [None, "0"])
def test_unoptimized_runtime_is_recorded_and_assertions_reject_mismatch(environment):
    result = launch(
        "from benchmarks import run; import json; "
        "print(json.dumps(run._validation_runtime())); run.assert_parity([], [1], 0, 0)",
        environment=environment,
    )
    assert result.returncode != 0
    assert "AssertionError: sequence length mismatch" in result.stderr
    assert json.loads(result.stdout) == {
        "optimization_level": 0,
        "pythonoptimize_environment": environment,
    }


def test_normal_cli_remains_available():
    result = launch("from benchmarks import run; run.main()", argv=("--help",))
    assert result.returncode == 0, result.stderr
    assert "--cases" in result.stdout
