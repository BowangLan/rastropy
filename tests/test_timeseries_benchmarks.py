"""Focused repository-facing time-series harness tests. Prepared, not executed.

Root integrates benchmarks.timeseries first and owns bounded execution. These
tests use tiny actual snapshots and pure controller mocks; no large fixture or
timing matrix is run. There are15 collected cases,including two threshold cases.
"""

import hashlib
import itertools
import json
import signal
import subprocess
import sys
from collections import Counter
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace

import pytest

import benchmarks
from benchmarks import timeseries as cli
from benchmarks.timeseries_support import snapshot, statistics

REPO = Path(benchmarks.__file__).resolve().parents[1]


def saved_array(np, root, manifest, reference):
    row = manifest["arrays"][reference["array_ref"]]
    path = root / row["blob"]["file"]
    assert snapshot.sha(path) == row["blob"]["sha256"]
    value = np.load(path, allow_pickle=False)
    assert value.dtype.str == row["dtype"] and list(value.shape) == row["shape"]
    assert hashlib.sha256(value.tobytes(order="C")).hexdigest() == row["payload_sha256"]
    return value, row


def test_even_median_keeps_half_integer_above_binary64_exact_range():
    base = 2**53
    observed = statistics.median([base + 3, base, base + 2, base + 1])
    assert type(observed) is Fraction
    assert observed == Fraction(2 * base + 3, 2)
    assert observed.denominator == 2


def test_balanced_orders_and_complete42_call_contract():
    warmup, rounds = statistics.orders()
    expected = Counter({order: 2 for order in itertools.permutations(("A1", "A2", "R"))})
    assert Counter(map(tuple, rounds)) == expected
    assert Counter(warmup) == Counter({"A1": 1, "A2": 1, "R": 1})
    assert statistics.orders() == (warmup, rounds), "fixed seed must replay the same order"
    schedule = statistics.schedule()
    assert len(schedule) == 42
    assert Counter(row[0] for row in schedule) == {"preflight": 3, "warmup": 3, "timed": 36}
    timed = [row for row in schedule if row[0] == "timed"]
    assert Counter(row[3] for row in timed) == {"A1": 12, "A2": 12, "R": 12}
    assert [(row[1], row[2]) for row in timed] == list(itertools.product(range(12), range(3)))


def test_full_AA_interval_rejects_high_speed_even_when_AA_median_is_one():
    samples = {
        "A1": [1_000_000] * 12,
        "A2": [800_000] * 6 + [1_200_000] * 6,
        "R": [1000] * 12,
    }
    summary = statistics.summarize(samples)
    assert summary["AA_ratio_exact"] == {"numerator": 1, "denominator": 1}
    assert summary["speed_CI95_lower_at_least_100"] is True
    low, high = summary["paired_AA_CI95"]
    assert low < 0.95 or high > 1.05
    assert summary["entire_AA_CI95_inside_095_105"] is False
    assert summary["qualified_100x_on_this_boundary"] is False
    assert summary["performance_verdict"] == "inconclusive_AA"
    assert summary["raw_samples_ns"] == samples


@pytest.mark.parametrize(("reference_ns", "qualifies"), [(99_999, False), (100_000, True)])
def test_exact100x_lower_bound_boundary(reference_ns, qualifies):
    samples = {"A1": [reference_ns] * 12, "A2": [reference_ns] * 12, "R": [1000] * 12}
    summary = statistics.summarize(samples)
    expected = Fraction(reference_ns, 1000)
    assert (
        summary["paired_speed_CI95_exact"]
        == [{"numerator": expected.numerator, "denominator": expected.denominator}] * 2
    )
    assert summary["entire_AA_CI95_inside_095_105"] is True
    assert summary["qualified_100x_on_this_boundary"] is qualifies


def test_snapshot_keeps_qnan_payload_and_zero_sign_while_reusing_blob(tmp_path):
    import numpy as np

    words = np.array([0x7FF8000000000011, 0xFFF80000000000A5, 0x8000000000000000, 0], dtype="<u8")
    values = words.view("<f8")
    store = snapshot.BlobStore(tmp_path / "blobs", np)
    first = snapshot.Snapshot(store)
    first_ref = first.array(values, "payload")
    copied = snapshot.Snapshot(store)
    copy_ref = copied.array(values.copy(), "payload")
    saved, original_row = saved_array(np, tmp_path, {"arrays": first.rows}, first_ref)
    _, copy_row = saved_array(np, tmp_path, {"arrays": copied.rows}, copy_ref)
    np.testing.assert_array_equal(saved.view("<u8"), words)
    assert original_row["blob"] == copy_row["blob"]
    assert len(list(store.root.glob("*.npy"))) == 1
    assert original_row["flags"]["OWNDATA"] is False
    assert copy_row["flags"]["OWNDATA"] is True


def test_distinct_nan_payload_or_signed_zero_is_not_deduplicated(tmp_path):
    import numpy as np

    a = np.array([0x7FF8000000000001, 0], dtype="<u8").view("<f8")
    b = np.array([0x7FF8000000000002, 0], dtype="<u8").view("<f8")
    c = np.array([0x7FF8000000000001, 0x8000000000000000], dtype="<u8").view("<f8")
    store = snapshot.BlobStore(tmp_path / "blobs", np)
    observed = snapshot.Snapshot(store)
    for value in (a, b, c):
        observed.array(value, "same_label")
    assert len({row["payload_sha256"] for row in observed.rows}) == 3
    assert len({row["blob"]["sha256"] for row in observed.rows}) == 3
    assert len(list(store.root.glob("*.npy"))) == 3


def test_strided_readonly_big_endian_snapshot_retains_logical_bytes(tmp_path):
    import numpy as np

    words = np.array(
        [0x7FF8000000000042, 1, 0, 2, 0x8000000000000000, 3, 0xFFF800000000002A, 4],
        dtype=">u8",
    )
    values = words.view(">f8")[::2]
    values.setflags(write=False)
    store = snapshot.BlobStore(tmp_path / "blobs", np)
    observed = snapshot.Snapshot(store)
    reference = observed.array(values, "noncontiguous")
    saved, row = saved_array(np, tmp_path, {"arrays": observed.rows}, reference)
    assert row["dtype"] == ">f8" and row["strides"] == [16]
    assert row["flags"]["C_CONTIGUOUS"] is False and row["flags"]["WRITEABLE"] is False
    np.testing.assert_array_equal(saved.view(">u8"), words[::2])
    assert saved.tobytes(order="C") == values.tobytes(order="C")


def test_actual_masked_Time_retains_both_jds_and_mask(tmp_path):
    import numpy as np
    from astropy.table import QTable
    from astropy.time import Time

    value = Time(
        np.ma.array([59000.123456789, 59001.234567891, 59002.345678912], mask=[0, 1, 0]),
        format="mjd",
        scale="tdb",
        precision=8,
    )
    table = QTable({"time": value})
    value = table["time"]
    store = snapshot.BlobStore(tmp_path / "blobs", np)
    manifest = snapshot.Snapshot(store).table(table)
    time_record = manifest["columns"][0]["time"]
    jd1, _ = saved_array(np, tmp_path, manifest, time_record["jd1"])
    jd2, _ = saved_array(np, tmp_path, manifest, time_record["jd2"])
    mask, _ = saved_array(np, tmp_path, manifest, time_record["mask"])
    assert jd1.tobytes() == np.asarray(value.jd1).tobytes()
    assert jd2.tobytes() == np.asarray(value.jd2).tobytes()
    np.testing.assert_array_equal(mask, [False, True, False])
    assert time_record["type"] == "astropy.time.core.Time"
    assert (time_record["format"], time_record["scale"], time_record["precision"]) == (
        "mjd",
        "tdb",
        8,
    )
    assert time_record["shape"] == [3]


def test_real_FITS_Undefined_and_unit_metadata_survive_table_snapshot(tmp_path):
    import numpy as np
    from astropy import units as u
    from astropy.io.fits.card import UNDEFINED, Undefined
    from astropy.table import QTable

    table = QTable({"flux": np.array([1.0, -0.0]) * u.electron / u.s})
    table["flux"].info.description = "electron rate"
    table.meta = {"singleton": UNDEFINED, "distinct": Undefined(), "negative_zero": -0.0}
    store = snapshot.BlobStore(tmp_path / "blobs", np)
    observed = snapshot.Snapshot(store).table(table)
    metadata = {row["key"]["value"]: row["value"] for row in observed["meta"]["ordered_items"]}
    assert metadata["singleton"]["type"] == "astropy.io.fits.card.Undefined"
    assert metadata["singleton"]["reference_singleton"] is True
    assert metadata["distinct"]["reference_singleton"] is False
    assert metadata["negative_zero"]["bits_be"] == "8000000000000000"
    flux = observed["columns"][0]
    assert flux["info"]["description"]["value"] == "electron rate"
    assert flux["unit"]["unit"] == str(u.electron / u.s)
    saved, _ = saved_array(np, tmp_path, observed, flux["data"])
    np.testing.assert_array_equal(saved.view("u8"), table["flux"].value.view("u8"))


def test_masked_quantity_keeps_masked_element_bits_and_unit(tmp_path):
    import numpy as np
    from astropy import units as u
    from astropy.table import QTable
    from astropy.utils.masked import Masked

    words = np.array([0x3FF0000000000000, 0x7FF8000000000199, 0x8000000000000000], dtype="u8")
    table = QTable()
    quantity = u.Quantity(words.view("f8"), unit=u.electron / u.s, copy=False)
    table["flux"] = Masked(quantity, mask=[False, True, False])
    store = snapshot.BlobStore(tmp_path / "blobs", np)
    observed = snapshot.Snapshot(store).table(table)
    flux = observed["columns"][0]
    values, _ = saved_array(np, tmp_path, observed, flux["data"])
    mask, _ = saved_array(np, tmp_path, observed, flux["mask"])
    np.testing.assert_array_equal(values.view("u8"), words)
    np.testing.assert_array_equal(mask, [False, True, False])
    assert flux["unit"]["unit"] == str(u.electron / u.s)


def test_blob_budget_refusal_retains_new_exact_bytes(tmp_path):
    import numpy as np

    values = np.array([1.0, -0.0, 3.0])
    store = snapshot.BlobStore(tmp_path / "blobs", np, limit_bytes=0)
    with pytest.raises(MemoryError, match="new exact bytes retained"):
        snapshot.Snapshot(store).array(values, "refused")
    pending = list(store.root.glob(".new-*.npy"))
    assert len(pending) == 1 and list(store.root.glob("[!.]*.npy")) == []
    assert np.load(pending[0], allow_pickle=False).tobytes() == values.tobytes()
    assert store.total_bytes == 0


def test_list_subprocess_forbids_scientific_imports():
    program = r"""
import importlib.abc
import io
import json
import runpy
import sys
from contextlib import redirect_stdout
forbidden = ("numpy", "astropy", "scipy", "rastropy", "erfa", "psutil")
class BlockScientificImports(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".")[0] in forbidden:
            raise RuntimeError("--list imported forbidden dependency: " + fullname)
sys.meta_path.insert(0, BlockScientificImports())
sys.argv = ["benchmarks.timeseries", "--list"]
buffer = io.StringIO()
with redirect_stdout(buffer):
    runpy.run_module("benchmarks.timeseries", run_name="__main__")
loaded = [name for name in sys.modules if name.split(".")[0] in forbidden]
print(json.dumps({"listing": json.loads(buffer.getvalue()), "forbidden_loaded": loaded}))
"""
    result = subprocess.run(
        [sys.executable, "-B", "-S", "-c", program],
        cwd=REPO,
        capture_output=True,
        text=True,
        timeout=20,
        check=True,
    )
    document = json.loads(result.stdout)
    assert document["forbidden_loaded"] == []
    assert len(document["listing"]["cases"]) == 8
    assert document["listing"]["policy"]["rounds"] == 12


@pytest.mark.skipif(
    sys.platform != "linux", reason="local resource runner explicitly supports Linux"
)
def test_missing_Kepler_is_unsupported_and_never_launches_worker(tmp_path, monkeypatch, capsys):
    output = tmp_path / "missing-input"

    def must_not_launch(*args, **kwargs):
        raise AssertionError("missing observed data launched a generated/worker substitute")

    monkeypatch.setattr(cli, "run_bounded", must_not_launch)
    monkeypatch.setattr(cli, "repo_pins", lambda: [])
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "benchmarks.timeseries",
            "--case",
            "kepler14280_nanmedian_operator",
            "--output",
            str(output),
        ],
    )
    with pytest.raises(SystemExit) as stop:
        cli.main()
    assert stop.value.code == 2
    summary = json.loads((output / "summary.json").read_text())
    assert [row["status"] for row in summary["results"]] == ["unsupported"]
    assert summary["publication_qualified"] is False
    assert not list(output.rglob("output-*.json"))
    assert json.loads(capsys.readouterr().out) == summary


@pytest.mark.skipif(sys.platform != "linux", reason="process-group controller is Linux-specific")
def test_resource_controller_kills_over_cap_tree_and_cleans_survivor(tmp_path, monkeypatch):
    import psutil

    calls = {"launch": 0, "group_kills": [], "wait": 0, "survivor_kills": 0}
    child = SimpleNamespace(pid=43210, returncode=None)

    class Process:
        def __init__(self, pid, rss):
            self.pid, self.rss, self.running = pid, rss, True

        def children(self, recursive):
            assert recursive is True
            return [survivor]

        def memory_info(self):
            return SimpleNamespace(rss=self.rss)

        def is_running(self):
            return self.running

        def status(self):
            return psutil.STATUS_RUNNING

        def kill(self):
            calls["survivor_kills"] += 1
            self.running = False

    root = Process(child.pid, cli.POLICY["max_RSS_bytes"] + 1)
    survivor = Process(child.pid + 1, 1)

    def launch(*args, **kwargs):
        calls["launch"] += 1
        assert kwargs["start_new_session"] is True
        return child

    def kill_group(pid, signum):
        calls["group_kills"].append((pid, signum))
        child.returncode = -signal.SIGKILL
        root.running = False

    def wait():
        calls["wait"] += 1
        return child.returncode

    child.poll, child.wait = lambda: child.returncode, wait
    monkeypatch.setattr(cli.subprocess, "Popen", launch)
    monkeypatch.setattr(cli.os, "killpg", kill_group)
    monkeypatch.setattr(psutil, "Process", lambda pid: root)
    monkeypatch.setattr(psutil, "wait_procs", lambda procs, timeout: (procs, []))
    terminal = cli.run_bounded(tmp_path / "unused-plan.json", tmp_path)
    assert terminal["resource_violation"] == "sampled_owned_process_tree_RSS_exceeded"
    assert terminal["returncode"] == -signal.SIGKILL
    assert terminal["peak_sampled_owned_RSS_bytes"] > cli.POLICY["max_RSS_bytes"]
    assert terminal["survivors_at_cleanup"] == [survivor.pid]
    assert terminal["remaining_after_cleanup"] == []
    assert calls == {
        "launch": 1,
        "group_kills": [(child.pid, signal.SIGKILL)],
        "wait": 1,
        "survivor_kills": 1,
    }
    assert terminal["no_retry"] is True
