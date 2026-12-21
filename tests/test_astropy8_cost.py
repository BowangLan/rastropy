"""The optional 8.0.3 build stays separate from the main Astropy 7 reference."""

import copy
import itertools
from collections import Counter

import pytest

from docs.benchmarks.astropy8_cost import run, study, worker
from docs.benchmarks.astropy8_replay import catalog, public


def test_nine_binary_archives_and_paired_probes():
    rows = list(catalog.records())
    assert len(rows) == 9
    assert sum(w["passed"] for w, _ in rows) == 15_573
    assert len({d["engine"] for _, d in rows}) == 9
    checks = [doc["infrared"]["result"] for _, doc in rows]
    assert all(row["counts"] == [13349, 1538] for row in checks)
    assert len({row["edges"] for row in checks}) == 1
    assert len({row["samples"] for row in checks}) == 3
    assert len({row["file"] for row in checks}) == 3
    assert catalog.REVISION.startswith(study.TAG.rsplit("-", 1)[1])
    assert (study.TAG, study.RELEASE) == (catalog.TAG, catalog.INDEX)
    assert len(study.FILES) == len(set(study.FILES)) == len(study.manifest())


def document(label):
    entry, record = next(r for r in catalog.records() if r[1]["machine"] == label)
    return entry, {
        "installed": 18,
        "probe": record,
        "source": entry["url"],
        "predictions": record["infrared"]["result"]["file"],
        "ztf": "bb853c2ed13e8c9339792169587155ec4d94691a09205668322fc47988a6a6ff",
    }


def test_vector_width_is_measured_at_runtime():
    entry, doc = document("x86_64")
    for lanes in (1, 4, 8):
        doc["probe"]["build"]["jackknife_variance_lanes"] = lanes
        public.compare(entry, doc)
    entry, doc = document("arm64")
    doc["probe"]["build"]["jackknife_variance_lanes"] = 4
    with pytest.raises(ValueError, match="lane count"):
        public.compare(entry, doc)


@pytest.mark.parametrize(
    "keys,wrong",
    [
        (("installed",), 17),
        (("predictions",), "1" * 64),
        (("ztf",), "3" * 64),
        (("source",), "moved"),
        (("probe", "engine"), "4" * 64),
        (("probe", "versions", "astropy"), "7.2.4"),
        (("probe", "build", "jackknife_variance_lanes"), 12),
        (("probe", "build", "kernel_threads"), 100),
        (("probe", "grids", 0, "same_mask"), False),
        (("probe", "grids", 1, "accepted"), 0),
        (("probe", "curves", 0, "matched"), False),
        (("probe", "infrared", "native_per_route"), 0),
    ],
)
def test_mismatched_download_fails_comparison(keys, wrong):
    entry, doc = document("x86_64")
    curr = doc
    for k in keys[:-1]:
        curr = curr[k]
    curr[keys[-1]] = wrong
    with pytest.raises(ValueError):
        public.compare(entry, doc)


def test_balanced_blocks_and_controls():
    warmup, *measured = study.plan()
    assert warmup == list(study.ARMS)
    assert study.plan(practice=True) == [warmup]
    assert len(measured) == 8
    for block in (measured[:4], measured[4:]):
        assert all(set(row) == set(study.ARMS) for row in zip(*block, strict=True))
        adjacent = [p for row in block for p in itertools.pairwise(row)]
        assert Counter(adjacent) == Counter(itertools.permutations(study.ARMS, 2))


def test_cpu_label_supports_arm_proc_cpuinfo():
    assert worker.processor("processor: 0\nmodel name : machine\n") == "machine"
    text = "processor: 0\nCPU implementer: 0x41\nCPU part : 0xd49\n"
    assert worker.processor(text) == "CPU implementer 0x41 / CPU part 0xd49"
    with pytest.raises(ValueError):
        worker.processor("processor: 0")


@pytest.mark.parametrize("arm", study.ARMS)
def test_survey_timing_has_distinct_controls_and_complete_state(arm):
    env = {"label": "x86"}
    engine = {"native": "a" * 64}
    rust = arm in ("rust", "repeat")
    row = dict(
        arm=arm,
        job="infrared",
        environment=study.digest(env),
        engine=engine if rust else None,
        accepted=1610 if rust else 0,
        restored=True,
        warnings=[],
        rss=999,
        pid=5,
        start="1",
        end="2",
    )
    for clock in ("cpu", "wall"):
        row[clock] = 60
        for key in ("prepare", "fit", "finish"):
            row[key + "_" + clock] = 20
    study.check_visit(row, "infrared", arm, env, engine)
    for field, value in (
        ("restored", False),
        ("arm", "unknown"),
        ("fit_cpu", 0),
        ("finish_wall", 1),
        ("start", "3"),
        ("engine", {}),
        ("environment", "x"),
        ("warnings", ["error"]),
        ("accepted", 1),
        ("cpu", 60.0),
        ("rss", 0),
        ("pid", True),
    ):
        other = copy.deepcopy(row)
        other[field] = value
        with pytest.raises(ValueError):
            study.check_visit(other, "infrared", arm, env, engine)


def test_journal_bytes_and_append_order(tmp_path):
    import hashlib

    checksum = hashlib.sha256()
    path = tmp_path / "records.jsonl"
    with path.open("xb") as stream:
        run.event(stream, checksum, {"record": 5, "first": 3})
        run.event(stream, checksum, {"record": 6})
    want = b'{"first":3,"record":5}\n{"record":6}\n'
    assert path.read_bytes() == want
    assert checksum.hexdigest() == hashlib.sha256(want).hexdigest()
    with pytest.raises(ValueError):
        study.canonical(float("nan"))
