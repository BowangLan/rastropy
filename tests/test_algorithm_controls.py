"""Algorithm controls are parity-gated, paired observations, not new baselines."""

import warnings
from collections import Counter
from random import Random
from types import SimpleNamespace

import numpy as np
import pytest

from benchmarks import run


def arguments(**overrides):
    values = dict(
        worker="fixture",
        tier="smoke",
        seed=817,
        image_fits=None,
        catalog_fits=None,
        memory_backend=None,
        repeats=5,
        warmups=2,
    )
    values.update(overrides)
    return SimpleNamespace(**values)


def fixture(controls=None, calls=None):
    calls = calls if calls is not None else Counter()

    def reference():
        calls["reference"] += 1
        return np.array([1, 2, 3], dtype=np.int64)

    def candidate():
        calls["candidate"] += 1
        return np.array([1, 2, 3], dtype=np.int64)

    return SimpleNamespace(
        name="fixture",
        reference=reference,
        candidate=candidate,
        elements=3,
        rtol=0.0,
        atol=0.0,
        description="deterministic fixture",
        category="test",
        controls=controls,
    )


def install(monkeypatch, workload):
    monkeypatch.setattr(run, "build", lambda *args: workload)
    monkeypatch.setattr(run, "_check_source", lambda expected=None: "source")
    monkeypatch.setattr(run, "_check_runtime", lambda expected=None: "runtime")


@pytest.mark.parametrize("kind", ["missing", "none", "empty"])
def test_default_keeps_exact_three_timing_keys_and_no_optional_report(monkeypatch, kind):
    workload = fixture(controls={} if kind == "empty" else None)
    if kind == "missing":
        del workload.controls
    install(monkeypatch, workload)
    monkeypatch.setattr(run, "_sample", lambda call: 4.0 if call is workload.reference else 1.0)
    result = run.worker(arguments())
    assert set(result["timings"]) == {"astropy", "astropy_control", "rastropy"}
    assert "algorithm_controls" not in result
    assert result["speedup"] == 4.0 and result["aa_ratio"] == 1.0
    assert result["performance_verdict"] == "faster"


def test_multiple_controls_warmups_paired_samples_and_descriptive_ratios(monkeypatch):
    calls = Counter()

    def numpy_control():
        calls["numpy"] += 1
        return np.array([1, 2, 3], dtype=np.int64)

    def fft_control():
        calls["fft"] += 1
        return np.array([1, 2, 3], dtype=np.int64)

    workload = fixture({"NumPy": numpy_control, "Astropy FFT": fft_control}, calls)
    install(monkeypatch, workload)
    settings = arguments()
    sample_order = []
    labels = {
        workload.reference: "reference",
        workload.candidate: "candidate",
        numpy_control: "numpy",
        fft_control: "fft",
    }
    durations = {"reference": 4.0, "candidate": 1.0, "numpy": 2.0, "fft": 8.0}

    def sample(call):
        sample_order.append(labels[call])
        call()
        return durations[labels[call]]

    monkeypatch.setattr(run, "_sample", sample)
    result = run.worker(settings)
    assert set(result["timings"]) == {
        "astropy",
        "astropy_control",
        "rastropy",
        "control:NumPy",
        "control:Astropy FFT",
    }
    assert calls == {
        "reference": 1 + settings.warmups + 2 * settings.repeats,
        "candidate": 1 + settings.warmups + settings.repeats,
        "numpy": 1 + settings.warmups + settings.repeats,
        "fft": 1 + settings.warmups + settings.repeats,
    }
    expected_order = []
    rng = Random(settings.seed)
    keys = ["astropy", "astropy_control", "rastropy", "control:NumPy", "control:Astropy FFT"]
    mapped = {
        "astropy": "reference",
        "astropy_control": "reference",
        "rastropy": "candidate",
        "control:NumPy": "numpy",
        "control:Astropy FFT": "fft",
    }
    for _ in range(settings.repeats):
        order = list(keys)
        rng.shuffle(order)
        expected_order.extend(mapped[key] for key in order)
    assert sample_order == expected_order
    assert result["speedup"] == 4.0 and result["aa_ratio"] == 1.0
    assert result["speedup_bootstrap_95_interval"] == [4.0, 4.0]
    assert result["performance_verdict"] == "faster"
    for label, key, ratio_a, ratio_r, raw in [
        ("NumPy", "control:NumPy", 2.0, 2.0, 2.0),
        ("Astropy FFT", "control:Astropy FFT", 0.5, 8.0, 8.0),
    ]:
        control = result["algorithm_controls"][label]
        assert control["timing_key"] == key
        assert control["parity"] == {
            "status": "passed_on_benchmark_input",
            "rtol": 0.0,
            "atol": 0.0,
            "warnings": [],
        }
        assert control["speedup_vs_astropy"] == ratio_a
        assert control["rastropy_speedup_vs_control"] == ratio_r
        assert control["rastropy_vs_control_bootstrap_95_interval"] == [ratio_r, ratio_r]
        assert control["interpretation"] == (
            "descriptive paired comparison; no separate control/control noise screen"
        )
        assert result["timings"][key]["seconds"] == [raw] * settings.repeats
        assert result["timings"][key]["median_seconds"] == raw


def test_wrong_control_value_prevents_every_timing_and_every_warmup(monkeypatch):
    calls = Counter()

    def good():
        calls["good"] += 1
        return np.array([1, 2, 3], dtype=np.int64)

    def wrong():
        calls["wrong"] += 1
        return np.array([1, 2, 4], dtype=np.int64)

    workload = fixture({"good": good, "wrong": wrong}, calls)
    install(monkeypatch, workload)
    monkeypatch.setattr(run, "_sample", lambda call: pytest.fail("must gate before any timing"))
    with pytest.raises(AssertionError):
        run.worker(arguments(warmups=3))
    assert calls == {"reference": 1, "candidate": 1, "good": 1, "wrong": 1}


@pytest.mark.parametrize(
    "control_warning", [None, ("different", UserWarning), ("matching", RuntimeWarning)]
)
def test_wrong_control_warnings_prevent_all_timings(monkeypatch, control_warning):
    calls = Counter()

    def call(label, message=None, category=UserWarning):
        calls[label] += 1
        if message is not None:
            warnings.warn(message, category)
        return np.array([1, 2, 3], dtype=np.int64)

    def control():
        return call("control", *(control_warning or ()))

    workload = fixture({"wrong warning": control})
    workload.reference = lambda: call("reference", "matching")
    workload.candidate = lambda: call("candidate", "matching")
    install(monkeypatch, workload)
    monkeypatch.setattr(run, "_sample", lambda call: pytest.fail("must gate before any timing"))
    with pytest.raises(AssertionError):
        run.worker(arguments())
    assert calls == {"reference": 1, "candidate": 1, "control": 1}


def test_matching_control_warnings_are_recorded(monkeypatch):
    def call():
        warnings.warn("observable", UserWarning)
        return np.array([1, 2, 3], dtype=np.int64)

    workload = fixture({"matching": call})
    workload.reference = workload.candidate = call
    install(monkeypatch, workload)
    monkeypatch.setattr(run, "_sample", lambda call: 1.0)
    result = run.worker(arguments(warmups=0))
    expected = [("builtins.UserWarning", "observable")]
    assert result["parity"]["warnings"] == expected
    assert result["algorithm_controls"]["matching"]["parity"]["warnings"] == expected


def test_control_failure_aborts_before_warmups_or_samples(monkeypatch):
    def bad():
        raise RuntimeError("control failed")

    workload = fixture({"failure": bad})
    install(monkeypatch, workload)
    monkeypatch.setattr(run, "_sample", lambda call: pytest.fail("must not time"))
    with pytest.raises(RuntimeError, match="control failed"):
        run.worker(arguments())


@pytest.mark.parametrize("label,value", [("", lambda: None), (7, lambda: None), ("bad", None)])
def test_control_definitions_are_validated_before_timing(monkeypatch, label, value):
    install(monkeypatch, fixture({label: value}))
    monkeypatch.setattr(run, "_sample", lambda call: pytest.fail("must not time"))
    with pytest.raises(ValueError, match="nonempty string labels"):
        run.worker(arguments())


def test_control_labels_cannot_replace_the_three_baseline_keys(monkeypatch):
    def control():
        return np.array([1, 2, 3], dtype=np.int64)

    workload = fixture({"astropy": control, "rastropy": control})
    install(monkeypatch, workload)
    monkeypatch.setattr(run, "_sample", lambda call: 1.0)
    result = run.worker(arguments(warmups=0, repeats=1))
    assert set(result["timings"]) == {
        "astropy",
        "astropy_control",
        "rastropy",
        "control:astropy",
        "control:rastropy",
    }


@pytest.mark.parametrize("backend", ["astropy", "rastropy"])
def test_memory_workers_ignore_algorithm_controls(monkeypatch, backend):
    calls = Counter()

    def forbidden():
        pytest.fail("memory workers must not evaluate algorithm controls")

    workload = fixture({"forbidden": forbidden}, calls)
    install(monkeypatch, workload)
    monkeypatch.setattr(run, "_sample", lambda call: pytest.fail("memory worker must not time"))
    result = run.worker(arguments(memory_backend=backend))
    assert calls == ({"reference": 1} if backend == "astropy" else {"candidate": 1})
    assert "timings" not in result and "algorithm_controls" not in result
    assert result["source_sha256"] == "source" and result["runtime_sha256"] == "runtime"


def test_source_and_runtime_guards_bracket_controls_in_all_phases(monkeypatch):
    trace = []

    def base():
        trace.append("base")
        return np.array([1, 2, 3], dtype=np.int64)

    def control():
        trace.append("control")
        return np.array([1, 2, 3], dtype=np.int64)

    workload = fixture({"algorithm": control})
    workload.reference = workload.candidate = base
    monkeypatch.setattr(run, "build", lambda *args: trace.append("build") or workload)

    def source(expected=None):
        trace.append(("source", expected))
        return "source"

    def runtime(expected=None):
        trace.append(("runtime", expected))
        return "runtime"

    monkeypatch.setattr(run, "_check_source", source)
    monkeypatch.setattr(run, "_check_runtime", runtime)
    monkeypatch.setattr(run, "_sample", lambda call: (call(), 1.0)[-1])
    run.worker(arguments(warmups=2, repeats=2))
    assert trace[:3] == [("source", None), ("runtime", None), "build"]
    assert trace[-2:] == [("source", "source"), ("runtime", "runtime")]
    assert trace.count("control") == 1 + 2 + 2


def test_control_comparison_uses_paired_bootstrap_with_the_same_rounds(monkeypatch):
    def control():
        return np.array([1, 2, 3], dtype=np.int64)

    workload = fixture({"drifting": control})
    install(monkeypatch, workload)
    rounds = {
        workload.reference: iter([4.0, 4.0, 8.0, 8.0, 12.0, 12.0, 16.0, 16.0, 20.0, 20.0]),
        workload.candidate: iter([1.0, 2.0, 3.0, 4.0, 5.0]),
        control: iter([2.0, 4.0, 6.0, 8.0, 10.0]),
    }
    monkeypatch.setattr(run, "_sample", lambda call: next(rounds[call]))
    result = run.worker(arguments(warmups=0))
    assert result["algorithm_controls"]["drifting"][
        "rastropy_vs_control_bootstrap_95_interval"
    ] == [2.0, 2.0]
    assert result["algorithm_controls"]["drifting"]["rastropy_speedup_vs_control"] == 2.0
    assert result["algorithm_controls"]["drifting"]["speedup_vs_astropy"] == 2.0


@pytest.mark.parametrize(
    "case,label",
    [
        ("histogram_uniform", "numpy_histogram_integer_bins"),
        ("image_wavelet", "astropy_convolve_fft"),
        ("image_dog", "astropy_convolve_fft"),
    ],
)
def test_real_existing_algorithm_controls_pass_workflow_gate(monkeypatch, case, label):
    from benchmarks.workloads import build

    workload = build(case, "smoke", rows=20_000 if case == "histogram_uniform" else None)
    assert label in workload.controls
    install(monkeypatch, workload)
    monkeypatch.setattr(run, "_sample", lambda call: 1.0)
    result = run.worker(arguments(worker=case, repeats=1, warmups=0))
    control = result["algorithm_controls"][label]
    assert control["parity"]["status"] == "passed_on_benchmark_input"
    assert result["timings"][control["timing_key"]]["seconds"] == [1.0]


def test_string_grouped_fixture_estimate_accounts_for_unicode_payload_copies():
    count = 1_000_000
    string_memory, _ = run._estimate("epoch_catalog_string", "medium", rows=count)
    numeric_memory, _ = run._estimate("epoch_catalog", "medium", rows=count)
    assert string_memory == count * 512 / 2**20 + 160
    assert numeric_memory == count * 256 / 2**20 + 160
    assert string_memory - 160 == 2 * (numeric_memory - 160)
