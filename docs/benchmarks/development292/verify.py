"""Audit the published records offline. No Gammapy or downloaded observations required."""

import copy
import json
import re
import sys
from pathlib import Path

from run import HERE, ORDERS, ROLES, sha, sources

FIRST_REVISION = "58446a60206f8f04ab58ac4532242442a4af3288"
FIRST_RUN = "49919372032"
FIRST_TRIALS = "49921572873"
REVISION = "faf0fbbb1fb3a4ceb55d6fd20f3c041a046992d9"
RUN = "49923570284"
TRIALS = "49923569988"
# Observer at FIRST_REVISION and REVISION, before the test cleanup changed.
OBSERVER = "97f217526565deb0de72d7a279bfe60ba70d5bff6050e9345eda60146d5f086e"
FITS = [86.11856659141594, 8.19809348750123]
OP = "gammapy.ParameterSensitivityEstimator.ts_asimov"
CALLS = {OP + "|rust|normalization": 4518, OP + "|gammapy|reference": 82}
REFERENCE_COUNTS = {
    tuple(FITS): 4600,
    (86.11856659143022, 8.198093487479282): 4603,
    (86.11856659141884, 8.198093487483177): 4609,
}


def dispatch(fits):
    n = REFERENCE_COUNTS[tuple(fits)]
    return {OP + "|rust|normalization": n - 82, OP + "|gammapy|reference": 82}


PRODUCTS = {f"spectrum_analysis/pha_obs{n}.fits" for n in [23523, 23526, 23559, 23592]}
PRODUCTS.add("spectrum_analysis/spectrum_dataset.yaml")


def need(ok, what):
    if not ok:
        raise ValueError(what)


def unique(entries):
    result = dict(entries)
    need(len(result) == len(entries), "duplicate JSON key")
    return result


def load(path):
    return json.loads(
        path.read_bytes(), object_pairs_hook=unique, parse_constant=lambda k: need(False, k)
    )


def hashes(items, n):
    need(
        len(items) == n
        and all(isinstance(s, str) and re.fullmatch("[0-9a-f]{64}", s) for s in items),
        "record digest",
    )


def check_worker(row, role, phase, info, stock):
    need((row["role"], row["phase"]) == (role, phase), "order")
    native = role == "current"
    need(row["native"] == (info["native"] if native else None), "native")
    need(row["calls"] == (dispatch(stock["fits"]) if native else {}), "dispatch")
    need(type(row["peak_kib"]) is int and row["peak_kib"] > 0, "memory")
    times = row["times"]
    need(
        len(times) == 109
        and all(len(t) == 2 and all(type(v) is int and v > 0 for v in t) for t in times),
        "clock",
    )
    need(row["raw_files"].keys() == PRODUCTS, "files")
    hashes(row["raw_files"].values(), 5)
    observed = row["observed"]
    need(
        observed["fits"] == stock["fits"] and all(0 < v < 100 for v in observed["fits"]),
        "fit results",
    )
    need(observed["snapshots"].keys() == load(HERE / "checkpoints.json").keys(), "checkpoints")
    hashes(observed["snapshots"].values(), 19)
    hashes(observed["plots"], 8)
    hashes([observed["stdout"], observed["stderr"]], 2)
    need(observed["products"].keys() == PRODUCTS, "products")
    hashes(observed["products"].values(), 5)
    need(all(len(w) == 5 for w in observed["warnings"]), "warning structure")
    need(observed == stock, "scientific or output difference")


def release_sources(first):
    files = sources()
    for key in ("Cargo.lock", "Cargo.toml", "pyproject.toml", "uv.lock"):
        files[key] = sha(HERE.parent / "builds/5efe330" / (key + ".txt"))
    files["build.rs"] = sha(HERE.parent / "builds/5efe330/build.rs.txt")
    files["src/rastropy/_config.py"] = sha(HERE.parent / "builds/5efe330/_config.py.txt")
    # Shared registration files at both recorded commits. The later
    # PointMeasures binding changes these independently of the Crab kernel.
    files["rust/src/lib.rs"] = "5e26b69df5149c13cd648d96e2ef42eb06cd7c53ef2addd821bf78a7946a6db5"
    files["src/rastropy/__init__.py"] = (
        "98045950c76df73b5cc603be6de1608398ea9d102f1792636765e655fe3d5345"
    )
    # Both measured commits precede the batched response grid. These are
    # SHA-256 digests of the measured Git blobs, independent of the reports.
    files["src/rastropy/_gammapy_sensitivity.py"] = (
        "228648dbe912634ec408ab33082593dfd9d271627f5f0d68c739e359fcec2b04"
    )
    if first:
        files["rust/src/asimov.rs"] = sha(HERE / "first/asimov.rs.txt")
    else:
        files["rust/src/asimov.rs"] = (
            "da94ab82a65aee7be7d057f5e77e408482a1c3d2d143bc4e977cb7637dd1f8b7"
        )
    return files


def validate(doc, slot):
    first = doc["info"]["job"] == FIRST_RUN
    revision, job = (FIRST_REVISION, FIRST_RUN) if first else (REVISION, RUN)
    info = doc["info"]
    need(info["revision"] == revision and info["job"] == job and info["slot"] == slot, "identity")
    need(info["sources"] == release_sources(first), "sources")
    hashes([info["native"], info["wheel"]], 2)
    need(len(info["affinity"]) == 1 and info["python"].startswith("3.12.16 "), "runtime")
    packages = {key.lower(): value for key, value in info["packages"].items()}
    for k, v in {"gammapy": "2.2", "astropy": "7.2.4", "numpy": "2.5.5", "scipy": "1.18.1"}.items():
        need(packages[k] == v, k)
    need("rastropy" not in packages, "stock installation")
    rows = doc["results"]
    need(len(rows) == 6, "missing run")
    stock = next(r["observed"] for r in rows if r["role"] == "stock")
    for i, row in enumerate(rows):
        check_worker(row, ROLES[ORDERS[slot][i % 3]], "warm" if i < 3 else "timed", info, stock)
    return stock


def check_trials(record, first, local=False):
    need(
        record["sources"] == release_sources(first)
        and record["observer"] == OBSERVER
        and record["qualification"] == sha(HERE / "qualify.py"),
        "trial source",
    )
    need(record["run"] == (None if local else FIRST_TRIALS if first else TRIALS), "trial run")
    need(record["calls"] == dispatch(record["facts"]), "trial dispatch")
    if local:
        need(record["facts"] == FITS and record["calls"] == CALLS, "local replay")
    hashes([record["native"], record["stdout"]], 2)
    groups = record["searches"]
    need(
        len(groups) == 41 and sum(g["count"] for g in groups) == sum(record["calls"].values()),
        "trial counts",
    )
    for group in groups:
        need(type(group["count"]) is int and group["count"] >= 101, "grid")
        hashes([group["after"], group["root"], *group["columns"]], 5)


def edits(doc):
    """Ensure corruption cannot become a benchmark win."""
    for mutation in (
        lambda r: r["times"][72].__setitem__(0, 0),
        lambda r: r["calls"].clear(),
        lambda r: r.__setitem__("role", "control"),
        lambda r: r["observed"]["plots"].reverse(),
        lambda r: r["observed"]["snapshots"].__setitem__("71", "a" * 64),
        lambda r: r["observed"]["warnings"].append(["x", "A", "b", "w.py", 37]),
        lambda r: r["observed"]["products"].clear(),
    ):
        other = copy.deepcopy(doc)
        mutation(next(r for r in other["results"] if r["role"] == "current"))
        try:
            validate(other, other["info"]["slot"])
        except ValueError:
            continue
        raise AssertionError("admitted a corrupt record")


def check_scaling(row, first, fit=FITS[0]):
    need(
        row["sources"] == release_sources(first) and row["script"] == sha(HERE / "scaling.py"),
        "scaling source",
    )
    need(row["shape"] == [4, 27] and row["fit"] == fit and len(row["affinity"]) == 1, "fit")
    hashes([row["signal"], row["background"], row["native"]], 3)
    for name, n, calls in (("medium", 32, 16384), ("large", 128, 2048), ("super", 1024, 16)):
        batch = row["tiers"][name]
        need((batch["rows"], batch["width"], batch["calls"]) == (n, n, calls), "stress size")
        hashes(batch["inputs"], 3)
        hashes(batch["outputs"], 8)
        for item, seq in zip(batch["rounds"], ("ABC", *ORDERS, *ORDERS), strict=True):
            need(
                item["order"] == seq and set(item["samples"]) == set(ROLES.values()), "stress order"
            )
            for t in item["samples"].values():
                need(len(t) == 2 and all(type(v) is int and v > 0 for v in t), "stress clock")


def verify():
    from analysis import read, summarize

    expected = load(HERE / "digests.json")
    required = {f"batch{i}.json" for i in range(6)}
    for prefix in ("", "first/"):
        required.update(prefix + f"slot{i}.json" for i in range(6))
        required.update(prefix + f"audit{i}.json" for i in range(3))
        required.add(prefix + "scaling.json")
        required.add(prefix + "qualification.json")
    need(set(expected) == required, "manifest")
    for path, digest in expected.items():
        need(sha(HERE / path) == digest, path)
    projections = {}
    groups = {}
    for first in (True, False):
        folder = HERE / "first" if first else HERE
        for i in range(6):
            doc = load(folder / f"slot{i}.json")
            need(doc["info"]["job"] == (FIRST_RUN if first else RUN), "release order")
            stock = validate(doc, i)
            key = tuple(stock["fits"])
            if not first:
                batch = load(HERE / f"batch{i}.json")
                check_scaling(batch, False, key[0])
                for field in ("native", "cpu", "affinity", "python"):
                    need(doc["info"][field] == batch[field], "batch worker identity")
            need(projections.setdefault(key, stock) == stock, "between-host projection")
            edits(doc)
        for name in ("qualification", "audit0", "audit1", "audit2"):
            trial = load(folder / (name + ".json"))
            check_trials(trial, first, name == "qualification")
            key = tuple(trial["facts"])
            need(
                groups.setdefault(key, trial["searches"]) == trial["searches"], "between-run search"
            )
        check_scaling(load(folder / "scaling.json"), first)
    old, new = (load(p / "scaling.json") for p in (HERE / "first", HERE))
    for name, previous in old["tiers"].items():
        for key in ("inputs", "outputs"):
            need(previous[key] == new["tiers"][name][key], "scaled values")
    html = (HERE / "results.html").read_text()
    embedded = html.split('id="records">', 1)[1].split("</script>", 1)[0]
    need(json.loads(embedded) == summarize(read()), "interactive summary")
    print("Verified 12 matched slots, 72 workers, 84 corruption checks and 8 trial audits")
    print("Distinct timed stock projections", len(projections), "and trial sequences", len(groups))


if __name__ == "__main__":
    if len(sys.argv) == 1:
        verify()
    else:
        for filename in sys.argv[1:]:
            doc = load(Path(filename))
            validate(doc, doc["info"]["slot"])
            edits(doc)
