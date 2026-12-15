"""The M17 measurements must preserve all observations before admitting samples."""

import itertools
from copy import deepcopy

import pytest

from benchmarks import m17, m17_series


def test_manifest_and_external_source():
    inputs = m17.manifest()
    sesame = inputs["sesame.txt"]
    m17.check_bytes(sesame["body"].encode("ascii"), sesame)
    require_names = {"guide.rst", "sesame.txt", "sia.xml"} | {f"{i}.fits.gz" for i in range(8)}
    assert set(inputs) == require_names
    assert inputs["guide.rst"]["sha256"] == m17.GUIDE
    assert all(f["url"].startswith("https://") for f in inputs.values())
    assert len({f["sha256"] for f in inputs.values()}) == 11
    with pytest.raises(ValueError, match="unrecognized"):
        m17.source_units(b">>> raise AssertionError()")
    with pytest.raises(ValueError):
        m17.check_bytes(b"0" * sesame["size"], sesame)


def test_protocol():
    protocol = list(m17_series.protocol())
    assert len(protocol) == 72
    for tier in m17.TIERS:
        orders = [tuple(arm for t, r, arm in protocol if t == tier and r == i) for i in range(8)]
        assert orders[0] == m17.ARMS
        assert set(orders[1:7]) == set(itertools.permutations(m17.ARMS))
        assert sorted(orders[7]) == sorted(m17.ARMS)


def test_worker_admission_fails_closed():
    result = dict(
        tier="super",
        arm="stock",
        native_sha256="release",
        versions={},
        python="3.12",
        evidence={"scalar": 1, "renders": ["png", "svg", "pdf"]},
        elapsed_ns=150,
        stages_ns=[20, 45, 55],
        peak_kib=1234,
        route=None,
    )
    archive = dict(observations={}, samples=[])
    m17_series.admit(archive, result, "super", 0, "stock")
    assert archive["samples"][0]["record_sha256"] == m17_series.signature(result)
    changed = deepcopy(result)
    changed["evidence"]["renders"][1] = "stale"
    with pytest.raises(ValueError, match="observation"):
        m17_series.admit(archive, changed, "super", 1, "stock")
    changed = dict(result, native_sha256="other")
    with pytest.raises(ValueError, match="build changed"):
        m17_series.admit(archive, changed, "super", 1, "stock")
    with pytest.raises(ValueError, match="unexpected worker"):
        m17_series.admit(archive, result, "large", 1, "reuse")
    assert len(archive["samples"]) == 1
