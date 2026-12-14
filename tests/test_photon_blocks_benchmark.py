"""Exercise the FITS-to-table runner offline and reject compromised journals."""

import copy
from contextlib import nullcontext

import numpy as np
import pytest
from astropy.io import fits

import rastropy as r
from benchmarks import photon_blocks as bench


def write_file(path, n):
    rng = np.random.default_rng(42)
    t = np.arange(n, dtype="f8") * 0.5
    t[t >= 125] += 50.0
    cols = [fits.Column(name="ENERGY", format="E", array=rng.random(n) * 10 + 1, unit="MeV")]
    cols.extend(fits.Column(name=f"ID{i}", format="J", array=np.arange(n)) for i in range(8))
    cols.append(fits.Column(name="TIME", format="D", array=t, unit="s"))
    events = fits.BinTableHDU.from_columns(cols, name="EVENTS")
    events.header["TIMEZERO"] = 0.0
    gti = fits.BinTableHDU.from_columns(
        [
            fits.Column(name="START", format="D", array=[0.0, 175.0]),
            fits.Column(name="STOP", format="D", array=[125.0, n + 200.0]),
        ],
        name="GTI",
    )
    fits.HDUList([fits.PrimaryHDU(), events, gti]).writeto(path)


def test_exposure_gaps_and_boundaries():
    t = np.array([1, 4, 11, 14])
    start, stop = np.array([1, 11]), np.array([4, 14])
    assert np.array_equal(bench.live_seconds(t, start, stop), [0.0, 3.0, 3.0, 6.0])
    for value in [0, 5, 10, 15]:
        with pytest.raises(ValueError, match="outside"):
            bench.live_seconds(np.array([value]), start, stop)
    with pytest.raises(ValueError, match="invalid"):
        bench.live_seconds(t, start, np.array([13, 14]))


@pytest.fixture(scope="module")
def sample(tmp_path_factory):
    path = tmp_path_factory.mktemp("photon") / "events.fits"
    write_file(path, 16384)
    observations = {}
    for case in bench.CASES:
        n = bench.SIZES[case][0]
        with r.capture_dispatch() as calls:
            expected = bench.measure(path, case, n, nullcontext)
            assert not calls
            actual = bench.measure(path, case, n, r.accelerate_bayesian_blocks)
        assert actual["output"] == expected["output"]
        assert calls["stats.bayesian_blocks", "rust", ""] == 1
        bench.check_output(actual["output"], case, n)
        observations[case] = expected["output"]
    return observations


def test_incomplete_last_minute_excluded(sample):
    bins = sample["minutes"]
    assert bins["points"] == 136 and bins["events"] == 136 * 120
    assert sample["spectrum"]["events"] == sample["arrival"]["events"] == 512


@pytest.fixture(scope="module")
def journal(sample):
    records = []
    for job in bench.jobs(bench.CASES, ["smoke"]):
        case, tier, turn, role = job
        tick = (8 if turn < 0 else 1) * (1 if role == "C" else 120)
        records.append(
            dict(
                job=job,
                file=bench.DATA[bench.FERMI][0],
                runner=bench.code(),
                rows=bench.SIZES[case][0],
                build=["a" * 64] * 3 if role == "C" else None,
                runtime=["3.12.16", "7.2.4", "2.5.5", "x86_64", 1],
                dispatch=[["stats.bayesian_blocks", "rust", "", 1]]
                if turn < 0 and role == "C"
                else [],
                ns=dict(zip(bench.STAGES, [5 * tick, tick, tick, 2 * tick], strict=True)),
                cpu_ns=tick,
                peak_kib=10,
                output=copy.deepcopy(sample[case]),
            )
        )
    return records


def test_gates_never_enter_timings_and_smoke_never_qualifies(journal):
    rows = bench.summarize(journal, bench.CASES, ["smoke"])
    assert len(rows) == 12
    assert all(r["ratio_ci"] == [120.0, 120.0] and r["stable"] and not r["qualifies"] for r in rows)
    assert rows[0]["median_ms"][2] == 5 / 1e6
    bench.validate(journal[:-1], bench.CASES, ["smoke"], complete=False)
    with pytest.raises(ValueError, match="schedule"):
        bench.validate(journal[:-1], bench.CASES, ["smoke"])


@pytest.mark.parametrize(
    "mutation",
    [
        "runner",
        "import",
        "dispatch",
        "timed",
        "observed",
        "edge",
        "output",
        "flags",
        "units",
        "count",
        "weights",
        "sample",
        "runtime",
        "order",
        "build",
        "stage",
        "size",
        "rss",
        "invalid",
    ],
)
def test_reject_changed_observations(journal, mutation):
    rows = copy.deepcopy(journal)
    last = rows[-1]
    out = last["output"]
    match mutation:
        case "runner":
            last["runner"][2] = "b" * 64
        case "import":
            rows[0]["build"] = ["b" * 64] * 3
        case "dispatch":
            rows[1]["dispatch"].clear()
        case "timed":
            last["dispatch"] = rows[1]["dispatch"]
        case "observed":
            last["file"] = "b" * 64
        case "edge":
            out["edges"][4] = "b" * 64
        case "output":
            out["columns"][-1][3][-1] = "b" * 64
        case "flags":
            out["counts"][3] += 1
        case "units":
            out["columns"][0][2] = "keV"
        case "count":
            out["events"] -= 1
        case "weights":
            out["weights"][2] = [1]
        case "sample":
            out["input"][4] = "b" * 64
        case "runtime":
            last["runtime"][-1] = 9
        case "order":
            rows.reverse()
        case "build":
            last["build"][0] = "b" * 64
        case "stage":
            last["ns"]["read_prepare"] *= 10
        case "size":
            last["rows"] += 1
        case "rss":
            last["peak_kib"] = 0
        case "invalid":
            out["blocks"] = 0
    with pytest.raises(ValueError):
        bench.summarize(rows, bench.CASES, ["smoke"])
