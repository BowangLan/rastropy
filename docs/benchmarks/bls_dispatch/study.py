"""Common checks for the weighted AVX-512 dispatch qualification on Linux x86-64."""

import json
import lzma
from pathlib import Path

from docs.benchmarks.bls_wide import study as pilot
from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.eclipse_selection.verify import BUILD

HERE = Path(__file__).resolve().parent
REFERENCE = pilot.HERE / "evidence" / "host0" / "cases00.json.xz"
REFERENCE_SHA = "cecbd1572bdcaa89ffc278e695215a2662aa72cdbbaa8e2b95ec3ceb8a915528"
MODES = ("stock", "standard", "counted")
UNIT = dict(cases=8192, seed=3902026, trials=172808)
WEIGHTED = dict(UNIT, seed=4272026, geometry=UNIT["seed"], objectives=2)


def check_controls(controls):
    """The installed Astropy wheel on this host decides which positions have no fit."""
    require(set(controls) == {"likelihood", "snr", "weighted"}, "boundary suites")
    for name, record in controls.items():
        spec = WEIGHTED if name == "weighted" else UNIT
        require(set(record) == {"counts", "sha256"}, "control evidence")
        require(pilot.HEX.fullmatch(record["sha256"]), "control digest")
        v = record["counts"]
        require(set(v) == set(spec) | {"compared", "delegated", "no_fit"}, "counts")
        require(all(type(x) is int for x in v.values()), "integer counts")
        require(all(v[k] == x for k, x in spec.items()), "boundary corpus")
        require(
            0 < v["delegated"] <= v["no_fit"] < v["compared"]
            and v["delegated"] < v["cases"]
            and v["compared"] + v["no_fit"] == v["trials"],
            "valid and invalid fits",
        )
    require(controls["likelihood"]["counts"] == controls["snr"]["counts"], "unit eligibility")


def reference():
    """Original stock Astropy answers, including the exact grid order on every star."""
    require(sha(REFERENCE) == REFERENCE_SHA, "archived record")
    raw = lzma.decompress(REFERENCE.read_bytes())
    data = json.loads(raw)
    require(raw == canonical(data), "original encoding")
    require(pilot.validate(data, False) == 2_156_728, "eligible trials")
    for v in data.values():
        require(sum(item["dense"] for item in v) == 539_182, "dense trials per setting")
    return data


def routing(mode, eligible, expected):
    if mode != "counted":
        return None
    return {
        key: [item["dense"] if eligible and weighted else 0 for item in expected[key]]
        for key, (weighted, _) in pilot.SETTINGS.items()
    }


def check(result, mode, eligible, expected):
    require(mode in MODES and type(eligible) is bool, "build and hardware")
    require(
        set(result)
        == {"mode", "build", "native", "wheel", "answers", "wide", "stack", "controls", "coverage"},
        "record fields",
    )
    require(result["mode"] == mode and result["stack"] == pilot.scores.STACK, "pinned environment")
    require(result["answers"] == digest(canonical(expected)), "reference match")
    require(
        canonical(result["wide"]) == canonical(routing(mode, eligible, expected)),
        "actual wide dispatch per call",
    )
    require(result["coverage"] == {k: len(expected[k]) for k in pilot.SETTINGS}, "case count")
    if mode == "stock":
        require(
            all(result[k] is None for k in ("native", "wheel", "build", "controls")),
            "stock process",
        )
        return
    require(all(pilot.HEX.fullmatch(result[k]) for k in ("native", "wheel")), "binary identities")
    build = result["build"].copy()
    pilot.scores.check_build(build)
    require(build.pop("jackknife_variance_lanes") in (4, 8), "lanes")
    require(digest(canonical(build)) == BUILD, "build options")
    check_controls(result["controls"])


def reconcile(reports, eligible):
    expected = reference()
    require(len(reports) == len(MODES), "all three processes")
    for item, mode in zip(reports, MODES, strict=True):
        check(item, mode, eligible, expected)
    _, standard, counted = reports
    require(standard["build"] == counted["build"], "same compiler options")
    require(standard["controls"] == counted["controls"], "same input, no-fit mask and answers")
    for k in ("wheel", "native"):
        require(standard[k] != counted[k], "distinct builds")
    return sum(sum(rows) for rows in counted["wide"].values())
