"""Incremental diagnostics survive failure without qualifying partial timings."""

import json
import random
import subprocess
import sys
from argparse import Namespace
from pathlib import Path
from types import SimpleNamespace

import pytest

from benchmarks import run
from benchmarks.workloads import Workload

IDENTITIES = {name + "_sha256": name + "-id" for name in ("source", "runtime", "inputs")}
ORIGINAL_SAMPLE = run._sample


def arguments(**overrides):
    values = dict(
        worker="units",
        tier="smoke",
        seed=319,
        repeats=2,
        warmups=1,
        image_fits=None,
        catalog_fits=None,
        memory_backend=None,
    )
    values.update(overrides)
    return Namespace(**values)


def events(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines()]


@pytest.fixture
def tiny_worker(monkeypatch):
    workload = Workload("units", lambda: 1.0, lambda: 1.0, 1)
    monkeypatch.setattr(run, "build", lambda *a: workload)
    monkeypatch.setattr(run, "_check_source", lambda expected=None: IDENTITIES["source_sha256"])
    monkeypatch.setattr(run, "_check_runtime", lambda expected=None: IDENTITIES["runtime_sha256"])
    monkeypatch.setattr(run, "_check_inputs", lambda *a: IDENTITIES["inputs_sha256"])
    monkeypatch.setattr(run, "_sample", lambda call: 0.25)
    return workload


def test_default_worker_has_no_journal_io_or_new_result_fields(monkeypatch, tiny_worker):
    monkeypatch.setattr(run, "_EventJournal", lambda *a: pytest.fail("journal must be opt-in"))
    result = run.worker(arguments())
    assert result["status"] == "passed"
    assert "events_path" not in result
    assert "event_journals" not in result


def test_journal_retains_order_raw_samples_gates_warmups_and_identities(
    monkeypatch, tmp_path, tiny_worker
):
    tiny_worker.controls = {"alternative": lambda: 1.0}
    directory = tmp_path / "worker"
    path = directory / "events.jsonl"
    durations = iter(range(1, 9))

    def sample(call):
        # The start event must already be visible to a separate reader while
        # the workload is running. The previous sample must also be flushed.
        observed = events(path)
        assert observed[-1]["event"] == "sample_start"
        assert len([item for item in observed if item["event"] == "sample_end"]) == (
            len([item for item in observed if item["event"] == "sample_start"]) - 1
        )
        return next(durations) / 100

    monkeypatch.setattr(run, "_sample", sample)
    result = run.worker(arguments(events_dir=directory))
    records = events(path)
    names = [item["event"] for item in records]
    assert names[0] == "worker_started" and names[-1] == "worker_completed"
    assert [item["sequence"] for item in records] == list(range(len(records)))
    assert [item["monotonic_ns"] for item in records] == sorted(
        item["monotonic_ns"] for item in records
    )
    for event in ("gate_start", "gate_end", "warmup_start", "warmup_end"):
        assert names.count(event) == 1
    assert names.index("gate_end") < names.index("warmup_start") < names.index("round_start")
    assert names.count("warmup_round_start") == names.count("warmup_round_end") == 1
    rng = random.Random(319)
    rounds = [item for item in records if item["event"] == "round_start"]
    for measurement_round, record in enumerate(rounds):
        expected_order = ["astropy", "astropy_control", "rastropy", "control:alternative"]
        rng.shuffle(expected_order)
        assert record["round"] == measurement_round and record["order"] == expected_order
        samples = [
            item
            for item in records
            if item["event"] == "sample_end" and item["round"] == measurement_round
        ]
        assert [item["backend"] for item in samples] == expected_order
        assert [item["position"] for item in samples] == list(range(4))
    for backend, summary in result["timings"].items():
        assert summary["seconds"] == [
            item["seconds"]
            for item in records
            if item["event"] == "sample_end" and item["backend"] == backend
        ]
    assert result["events_path"] == str(path.resolve())
    for record in records:
        if record["event"] in ("identity_verified", "final_identity_verified", "worker_completed"):
            assert {name: record[name] for name in IDENTITIES} == IDENTITIES


def test_journal_writes_stay_outside_the_workload_clock(monkeypatch, tmp_path, tiny_worker):
    observed = []
    original_emit = run._EventJournal.emit

    def emit(self, event, **values):
        observed.append(event)
        original_emit(self, event, **values)

    def clock():
        observed.append("clock")
        return len(observed) * 100

    tiny_worker.reference = tiny_worker.candidate = lambda: observed.append("call") or 1.0
    monkeypatch.setattr(run._EventJournal, "emit", emit)
    monkeypatch.setattr(run.time, "perf_counter_ns", clock)
    monkeypatch.setattr(run, "_sample", ORIGINAL_SAMPLE)
    run.worker(arguments(events_dir=tmp_path, repeats=1, warmups=0))
    for index, value in enumerate(observed):
        if value == "sample_start":
            assert observed[index : index + 5] == [
                "sample_start",
                "clock",
                "call",
                "clock",
                "sample_end",
            ]


@pytest.mark.parametrize("stage", ["gate", "warmup", "sample", "final_identity"])
def test_worker_failure_keeps_partial_events_without_completion(
    monkeypatch, tmp_path, tiny_worker, stage
):
    if stage == "gate":
        tiny_worker.candidate = lambda: 2.0
    elif stage == "warmup":
        calls = iter([1.0])
        tiny_worker.candidate = lambda: next(calls)
    elif stage == "sample":
        samples = iter([0.25])
        monkeypatch.setattr(run, "_sample", lambda call: next(samples))
    else:

        def check(expected=None):
            if expected is not None:
                raise RuntimeError("source changed")
            return IDENTITIES["source_sha256"]

        monkeypatch.setattr(run, "_check_source", check)
    with pytest.raises((AssertionError, StopIteration, RuntimeError)):
        run.worker(arguments(events_dir=tmp_path))
    records = events(tmp_path / "events.jsonl")
    assert records[-1]["event"] == "worker_failed"
    assert records[-1]["error"] or records[-1]["exception_type"] == "StopIteration"
    assert "worker_completed" not in [item["event"] for item in records]
    assert all("speedup" not in item and "performance_verdict" not in item for item in records)
    if stage == "sample":
        assert len([item for item in records if item["event"] == "sample_end"]) == 1
        assert records[-1]["last_event"] == "sample_start"


def invoke_main(monkeypatch, tmp_path, *options):
    output = tmp_path / "result.json"
    directory = tmp_path / "journals"
    monkeypatch.setattr(run, "_metadata", lambda a: dict(IDENTITIES))
    monkeypatch.setattr(run, "_estimate", lambda *a: (1, False))
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "benchmark",
            "--cases",
            "units",
            "--tier",
            "smoke",
            "--events-dir",
            str(directory),
            "--output",
            str(output),
            *options,
        ],
    )
    return output, directory


def completed_process(command, **kwargs):
    directory = Path(command[command.index("--events-dir") + 1])
    backend = (
        command[command.index("--memory-backend") + 1]
        if "--memory-backend" in command
        else "paired"
    )
    journal = run._EventJournal(directory)
    journal.emit("worker_completed", case="units", tier="smoke", backend=backend, **IDENTITIES)
    journal.close()
    result = (
        {"peak_rss_mib": 100}
        if backend != "paired"
        else {"case": "units", "tier": "smoke", "status": "passed", "speedup": 2}
    )
    return SimpleNamespace(stdout=json.dumps(result))


def test_coordinator_passes_distinct_paths_to_timing_and_memory_workers(monkeypatch, tmp_path):
    output, directory = invoke_main(monkeypatch, tmp_path, "--memory")
    launched = []

    def launch(command, **kwargs):
        launched.append(command)
        return completed_process(command, **kwargs)

    monkeypatch.setattr(subprocess, "run", launch)
    run.main()
    result = json.loads(output.read_text())["results"][0]
    assert result["status"] == "passed"
    paths = [command[command.index("--events-dir") + 1] for command in launched]
    assert paths == [
        str(directory / "units" / "smoke" / backend)
        for backend in ("timing", "memory-astropy", "memory-rastropy")
    ]
    assert set(result["event_journals"]) == {
        "coordinator",
        "timing",
        "memory:astropy",
        "memory:rastropy",
    }
    assert all(Path(path).is_file() for path in result["event_journals"].values())
    assert events(result["event_journals"]["coordinator"])[-1]["event"] == "case_completed"


@pytest.mark.parametrize("failure", ["incomplete", "identity", "memory_timeout"])
def test_partial_or_unverified_journal_cannot_qualify_performance(monkeypatch, tmp_path, failure):
    options = ("--memory",) if failure == "memory_timeout" else ()
    output, _ = invoke_main(monkeypatch, tmp_path, *options)
    launched = []

    def launch(command, **kwargs):
        launched.append(command)
        if failure == "memory_timeout" and "--memory-backend" in command:
            raise subprocess.TimeoutExpired(command, 1)
        completed = completed_process(command, **kwargs)
        path = Path(command[command.index("--events-dir") + 1]) / "events.jsonl"
        record = events(path)[0]
        if failure == "incomplete":
            record["event"] = "sample_end"
        elif failure == "identity":
            record["source_sha256"] = "changed"
        path.write_text(json.dumps(record) + "\n")
        return completed

    monkeypatch.setattr(subprocess, "run", launch)
    with pytest.raises(SystemExit) as error:
        run.main()
    assert error.value.code == 1
    result = json.loads(output.read_text())["results"][0]
    assert result["status"] == "failed"
    assert "speedup" not in result and "performance_verdict" not in result
    assert len(launched) == (2 if failure == "memory_timeout" else 1)
    failure_event = events(result["event_journals"]["coordinator"])[-1]
    assert failure_event["event"] == "case_failed"
    assert failure_event["events_path"] in result["event_journals"].values()


def test_timeout_preserves_flushed_raw_samples_and_coordinator_failure(monkeypatch, tmp_path):
    output, _ = invoke_main(monkeypatch, tmp_path, "--timeout", "5")
    real_run = subprocess.run
    # Use the real worker, real journal and subprocess timeout, with a constant
    # fixture and synthetic samples so this never runs an astronomy benchmark.
    script = """
import time
from benchmarks import run
from benchmarks.workloads import Workload
run._check_source = lambda expected=None: 'source-id'
run._check_runtime = lambda expected=None: 'runtime-id'
run._check_inputs = lambda *a: 'inputs-id'
run.build = lambda *a: Workload('units', lambda: 1.0, lambda: 1.0, 1)
calls = 0
def sample(call):
    global calls
    calls += 1
    if calls > 1:
        time.sleep(30)
    return 0.25
run._sample = sample
run.main()
"""
    launched = []

    def launch(command, **kwargs):
        launched.append(command)
        return real_run([command[0], "-c", script, *command[3:]], **kwargs)

    monkeypatch.setattr(subprocess, "run", launch)
    with pytest.raises(SystemExit):
        run.main()
    result = json.loads(output.read_text())["results"][0]
    assert result["status"] == "failed" and "timed out" in result["error"]
    assert "speedup" not in result and "performance_verdict" not in result
    records = events(result["event_journals"]["timing"])
    assert [item["seconds"] for item in records if item["event"] == "sample_end"] == [0.25]
    assert records[-1]["event"] == "sample_start"
    assert "worker_completed" not in [item["event"] for item in records]
    failure = events(result["event_journals"]["coordinator"])[-1]
    assert failure["event"] == "case_failed" and failure["exception_type"] == "TimeoutExpired"
    assert len(launched) == 1


def test_nonempty_case_directory_is_rejected_without_overwriting_or_launch(monkeypatch, tmp_path):
    output, directory = invoke_main(monkeypatch, tmp_path)
    case_directory = directory / "units" / "smoke"
    case_directory.mkdir(parents=True)
    existing = case_directory / "events.jsonl"
    existing.write_bytes(b"previous run\n")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("must not launch"))
    with pytest.raises(SystemExit):
        run.main()
    result = json.loads(output.read_text())["results"][0]
    assert result["status"] == "failed" and "must be empty" in result["error"]
    assert result["events_dir"] == str(case_directory)
    assert existing.read_bytes() == b"previous run\n"


def test_nonempty_worker_directory_is_rejected_before_setup(monkeypatch, tmp_path, tiny_worker):
    existing = tmp_path / "raw.jsonl"
    existing.write_bytes(b"retained\n")
    monkeypatch.setattr(run, "build", lambda *a: pytest.fail("must not build"))
    with pytest.raises(ValueError, match="must be empty"):
        run.worker(arguments(events_dir=tmp_path))
    assert existing.read_bytes() == b"retained\n"
