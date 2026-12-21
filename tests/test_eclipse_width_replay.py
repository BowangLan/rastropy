"""Independent duration constraints, provenance, first-tie identity and ordered masks."""

import platform
from copy import deepcopy

import numpy as np
import pytest

import rastropy as rt
from benchmarks.keller_bls import grid
from docs.benchmarks.eclipse_grid.study import digest
from docs.benchmarks.half_orbit import certificate, oracle, search

NATIVE_X86 = platform.machine() == "x86_64"


def example(band="short", score="likelihood", weighted=True, flat=False):
    rng = np.random.default_rng(227037)
    t = np.r_[0.0, np.sort(rng.uniform(0, 0.065, 67)), 0.065]
    data = t, np.zeros_like(t) if flat else rng.normal(size=len(t)), rng.uniform(0.03, 0.11, len(t))
    p, w, df = grid(band, float(np.ptp(t)))
    raw = search.run(data, p, w, score, weighted, rt)
    result = dict(raw, df=df, n=len(p), method="complete")
    old = result["original"]
    first = old["candidate"]
    ref = dict(
        candidate=first,
        no_fit=old["no_fit"],
        peak=first["power"],
        winner=first["index"],
        sha256=dict(old["hashes"], mask=old["mask"]),
        sizes=[len(t), len(p), len(w)],
        widths=w.tolist(),
        df=df,
        baseline_days=float(t[-1]),
        oversample=10,
        objective=score,
        input_sha256=digest(np.stack(data[:2])),
    )
    return data, ref, result


@pytest.mark.parametrize("band", ["short", "long"])
@pytest.mark.parametrize("score", ["likelihood", "snr"])
@pytest.mark.parametrize("weighted", [True, False])
def test_independent_peaks_masks_and_complete_or_partial_records(band, score, weighted):
    data, ref, result = example(band, score, weighted)
    stats = certificate.band(
        data, band, ref, result, weighted, "complete", grids=True, refit=NATIVE_X86
    )
    assert stats["periods"] == stats["full_periods"] + stats["reused"]
    assert stats["refit"] == stats["subset_periods"] <= stats["removed"]
    assert stats["solutions"] == len(result["ties"])
    p, w, _ = grid(band, ref["baseline_days"])
    body = search.run(data, p, w, score, weighted, rt, complete=False)
    part = dict(body, df=ref["df"], n=len(p), method="subset")
    stats = certificate.band(
        data, band, ref, part, weighted, "subset", grids=False, refit=NATIVE_X86
    )
    assert stats["full_periods"] == 0 and stats["solutions"] == 1
    assert part["winner"] == result["winner"]


@pytest.fixture(scope="module")
def ties():
    return example(weighted=False, flat=True)


def test_all_tied_grid_positions_and_padding(ties):
    data, ref, result = ties
    stats = certificate.band(data, "short", ref, result, False, "complete")
    assert stats["solutions"] == len(result["ties"]) == ref["sizes"][1]
    assert result["winner"]["index"] == result["proof"]["refit"] == 0
    assert stats["changed"] == 0
    first = dict(n=result["n"], df=result["df"], solution=result["solution"], method="unchanged")
    assert certificate.band(data, "short", ref, first, False, "unchanged")["solutions"] == 1


@pytest.mark.parametrize(
    "case",
    [
        "gap",
        "overlap",
        "duration",
        "extra_region",
        "empty",
        "indices",
        "mask",
        "trial_count",
        "outside",
        "nonphysical",
        "competitor",
        "score",
        "omitted_last",
        "selection",
        "upper",
        "unrestricted",
        "no_fit",
        "bad_route",
        "native",
        "width_hash",
        "clock",
        "set",
        "wrong_order",
        "array_name",
        "transit",
        "interval",
        "fingerprint",
        "photometry",
    ],
)
def test_changed_evidence_rejected(ties, case):
    data, ref, result = deepcopy(ties)
    old = result["original"]
    spans = result["regions"]
    peak = result["solution"]
    if case == "gap":
        spans[1]["start"] += 1
    elif case == "overlap":
        spans[0]["stop"] += 1
    elif case == "duration":
        spans[-1]["widths"] -= 1
    elif case == "extra_region":
        spans.append(spans[-1])
    elif case == "empty":
        result["winner"] = None
    elif case == "indices":
        result["winner"]["positions"] = "0" * 64
    elif case == "mask":
        result["ties"][-1]["mask"] = "0" * 64
    elif case == "trial_count":
        result["n"] += 1
    elif case == "outside":
        result["ties"][-1]["candidate"]["index"] = result["n"]
    elif case == "nonphysical":
        peak["candidate"]["duration"] = peak["candidate"]["days"]
    elif case == "competitor":
        result["proof"]["refit"] = 1
    elif case == "score":
        result["winner"]["power"] += 1
    elif case == "omitted_last":
        result["ties"].pop()
    elif case == "selection":
        result["ties"][-1]["candidate"]["accepted"] = not result["ties"][-1]["candidate"][
            "accepted"
        ]
    elif case == "upper":
        result["proof"]["floor"] = 1
    elif case == "unrestricted":
        old["hashes"]["depth"] = "0" * 64
    elif case == "no_fit":
        old["no_fit"] = [42]
    elif case == "bad_route":
        spans[-1]["full"]["route"] = ["astropy", "unknown"]
    elif case == "native":
        old["route"][1] = "fast snr grid"
    elif case == "width_hash":
        spans[-1]["full"]["hashes"]["period"] = "0" * 64
    elif case == "clock":
        result["time"] = 1
    elif case == "set":
        result["ties"][3]["candidate"]["index"] = 2
    elif case == "wrong_order":
        result["ties"].reverse()
    elif case == "array_name":
        old["hashes"]["flux"] = old["hashes"].pop("depth")
    elif case == "transit":
        result["ties"][-1]["values"]["transit_time"] += 1
    elif case == "interval":
        ref["df"] *= 1.1
    elif case == "fingerprint":
        result["proof"]["positions"] = "0" * 64
    else:
        data[1][0] = 1.0
    with pytest.raises(ValueError):
        certificate.band(data, "short", ref, result, False, "complete", grids=True)


def test_positive_half_bin_width_and_stored_equality():
    ref = {"widths": [0.625, 0.65625]}
    assert oracle.permitted(ref, 2 * 0.6875) == 2
    assert oracle.permitted(ref, np.nextafter(2 * 0.6875, 0)) == 1
    with pytest.raises(ValueError, match="at least one"):
        oracle.permitted(ref, np.nextafter(2 * 0.625, 0))


def test_no_companion_values_admitted_at_undefined_outputs():
    scores = dict(
        n=13,
        no_fit=[2, 9],
        widths=1,
        route=["astropy", certificate.LIMIT],
        hashes=dict.fromkeys(certificate.SCIENCE, "a" * 64),
    )
    certificate.outputs(scores, 13, 1, "snr", certificate.Counter(), "subset")
    scores["route"] = ["rust", "fast snr grid"]
    with pytest.raises(ValueError, match="dispatch"):
        certificate.outputs(scores, 13, 1, "snr", certificate.Counter(), "subset")
