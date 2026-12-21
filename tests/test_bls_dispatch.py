"""Check the per-call CPU gate independently of CPU support on a test machine."""

import json
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pytest

from docs.benchmarks.bls_dispatch import study, worker
from docs.benchmarks.eclipse_grid.study import canonical, digest


@pytest.fixture(scope="module")
def cases():
    verified = study.reference()
    with patch.object(study, "reference", return_value=verified):
        yield verified


def controls():
    path = study.HERE.parent / "doctor_check" / "7" / "x86312.json"
    sample = json.loads(path.read_bytes())
    unit = sample["unweighted"].copy()
    del unit["objectives"]
    return {
        "likelihood": dict(counts=unit.copy(), sha256="0" * 64),
        "snr": dict(counts=unit.copy(), sha256="1" * 64),
        "weighted": dict(counts=sample["weighted"], sha256="2" * 64),
    }


def synthetic(cases, eligible):
    # Borrow compiler options from an actual Linux trial. No simulated runner
    # or timings appear in the published evidence.
    path = study.REFERENCE.with_name("journal.jsonl")
    with path.open("rb") as stream:
        for line in stream:
            build = json.loads(line).get("visit", {}).get("build")
            if build:
                break
    result = []
    for i, mode in enumerate(study.MODES):
        result.append(
            dict(
                mode=mode,
                build=deepcopy(build) if i else None,
                native=str(i) * 64 if i else None,
                wheel=str(i + 3) * 64 if i else None,
                controls=controls() if i else None,
                answers=digest(canonical(cases)),
                stack=study.pilot.scores.STACK,
                coverage={k: 66 for k in cases},
                wide=study.routing(mode, eligible, cases),
            )
        )
    return result


@pytest.mark.parametrize("eligible", [True, False])
def test_actual_grid_dense_counts(cases, eligible):
    reports = synthetic(cases, eligible)
    counts = reports[-1]["wide"]
    for k in ("likelihood", "snr", "weighted_likelihood", "weighted_snr"):
        assert len(counts[k]) == 66
        if eligible and k.startswith("weighted_"):
            assert sum(counts[k]) == 539_182
            assert 0 < min(counts[k]) < max(counts[k]) == 8192
        else:
            assert counts[k] == [0] * 66
    assert study.reconcile(reports, eligible) == (1_078_364 if eligible else 0)


@pytest.mark.parametrize("key", study.pilot.SETTINGS)
def test_one_period_on_wrong_path(cases, key):
    reports = synthetic(cases, True)
    reports[-1]["wide"][key][0] += 1
    with pytest.raises(ValueError, match="wide dispatch"):
        study.reconcile(reports, True)


def test_equal_total_cannot_hide_misrouting(cases):
    reports = synthetic(cases, True)
    counts = reports[-1]["wide"]["weighted_snr"]
    counts[counts.index(min(counts))] += 1
    counts[counts.index(max(counts))] -= 1
    assert sum(counts) == 539_182
    with pytest.raises(ValueError, match="wide dispatch"):
        study.reconcile(reports, True)


@pytest.mark.parametrize("column", ["coverage", "stack", "answers", "build", "wide", "controls"])
def test_stock_process_must_be_clean(cases, column):
    stock = synthetic(cases, True)[0]
    stock[column] = {}
    with pytest.raises(ValueError):
        study.check(stock, "stock", True, cases)


@pytest.mark.parametrize("column", ["native", "wheel"])
def test_same_build_cannot_be_compared_to_itself(cases, column):
    reports = synthetic(cases, False)
    reports[-1][column] = reports[1][column]
    with pytest.raises(ValueError, match="distinct builds"):
        study.reconcile(reports, False)


@pytest.mark.parametrize("suite", ["likelihood", "snr", "weighted"])
@pytest.mark.parametrize("field", ["seed", "cases", "no_fit", "trials", "compared", "delegated"])
def test_corrupt_counts(suite, field):
    values = controls()
    values[suite]["counts"][field] = 0
    with pytest.raises(ValueError):
        study.check_controls(values)


def test_counts_are_checked_against_local_astropy(cases):
    reports = synthetic(cases, False)
    c = reports[-1]["controls"]["weighted"]
    c["counts"]["compared"] += 1
    c["counts"]["no_fit"] -= 1
    study.check_controls(reports[-1]["controls"])
    with pytest.raises(ValueError, match="same input"):
        study.reconcile(reports, False)
    reports[1]["controls"] = deepcopy(reports[-1]["controls"])
    assert study.reconcile(reports, False) == 0
    c["sha256"] = "9" * 64
    with pytest.raises(ValueError, match="same input"):
        study.reconcile(reports, False)


def test_capture_preserves_call_and_skips_only_undefined_companions():
    inputs = [np.array([0.0, 1.0]) for _ in range(5)]
    columns = [np.array([2.0, 3.0]) for _ in range(7)]
    columns[0][1] = -np.inf

    def reference(*args):
        assert args[-2:] == (5, True)
        return columns

    def exercise(n):
        for _ in range(n):
            assert suite.bls_impl(*inputs, 5, True) is columns
        return {"cases": n}

    suite = SimpleNamespace(stress=exercise, bls_impl=reference)
    original = worker.boundary(suite, 2)
    assert suite.bls_impl is reference
    columns[1][1] = np.nan
    assert worker.boundary(suite, 2) == original
    for column in columns:
        old = column[0]
        column[0] = np.nextafter(old, np.inf)
        assert worker.boundary(suite, 2) != original
        column[0] = old
    for x in inputs:
        x[0] = -0.0
        assert worker.boundary(suite, 2) != original
        x[0] = 0
    columns[0][:] = [-np.inf, 2]
    assert worker.boundary(suite, 2) != original
    columns[0][1] = np.nan
    with pytest.raises(ValueError, match="well-defined"):
        worker.boundary(suite, 2)
    assert suite.bls_impl is reference
