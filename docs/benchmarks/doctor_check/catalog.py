"""Validate published wheel identities against native job results, without executing the wheel."""

import hashlib
import json
import re
from pathlib import Path
from urllib.parse import quote

from docs.benchmarks.astropy8_replay import probe
from docs.benchmarks.astropy8_replay.catalog import HOSTS, PYTHONS
from docs.benchmarks.development275.schedule import ROOT, require, sha

HERE = Path(__file__).resolve().parent
REVISION = "c4cadf29df8933ca400925d7597bca636fa50e4f"
TAGS = {7: "preview-20261221-c4cadf2", 8: "timeseries8-20261221-c4cadf2"}
RUNS = {7: 50761153304, 8: 50761181366}
VERSIONS = {7: "0.13.0", 8: "0.13.0+astropy8"}
REFERENCE = {7: "7.2.4", 8: "8.0.3"}
INSTALLED = {7: 176, 8: 19}
CHECKSUMS = {
    7: "a64009dbea472e944093e671b3a17c1a8711b530b9430ccaeb9fa201c7b6785b",
    8: "b40dfd3df00d022d698d92d32fcd3f0c7aac5682f5694dac9cc7913fba5fcb1b",
}
PASSED = {
    7: {"x86": 2355, "arm": 1586, "apple": 1586},
    8: {"x86": 2298, "arm": 1605, "apple": 1605},
}
LIBRARIES = json.loads((HERE.parent / "astropy8_replay/wheels.json").read_bytes())
REPO = "https://github.com/BowangLan/rastropy"
CASES = (
    ("measurements", "rust", "measures"),
    ("ten events", "astropy", "event fitness requires 32"),
    ("likelihood", "rust", "fast likelihood"),
    ("weighted snr", "rust", "fast snr"),
    ("seven periods", "astropy", "BLS requires at least 8"),
)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def name(edition, host, py):
    abi = "cp" + py.replace(".", "")
    return f"rastropy-{VERSIONS[edition]}-{abi}-{abi}-{HOSTS[host][3]}.whl"


def key(host, py):
    return HOSTS[host][0] + py.replace(".", "")


def routes(report, disabled):
    require(len(report["probes"]) == 5, "five cases")
    require(set(report["issues"]) == {"bayesian-blocks", "transit-search"}, "scope checks")
    for issue in report["issues"].values():
        require(
            issue.startswith("acceleration disabled") if disabled else issue is None,
            "runtime admission",
        )
    for i, (item, (case, route, why)) in enumerate(zip(report["probes"], CASES, strict=True)):
        op = "stats.bayesian_blocks" if i < 2 else "BoxLeastSquares.power"
        require(
            (item["name"], item["expected"], item["operation"]) == (case, route, op),
            "case identity",
        )
        require(item["matched"] is True and item["restored"] is True, "output and bindings")
        observed = ("inactive" if i < 2 else "astropy") if disabled else route
        require(item["backend"] == observed, "execution route")
        require(item["status"] == ("unavailable" if disabled else "passed"), "probe status")
        require(item["reason"].startswith("acceleration disabled" if disabled else why), "reason")


def inspect(edition, host, py, record):
    require(py in PYTHONS and host in HOSTS, "platform matrix")
    label, system, machine, tag, target = HOSTS[host]
    require(record["filename"] == name(edition, host, py), "wheel name")
    build = record["build"]
    require(build["target"] == target and build["crate_version"] == VERSIONS[edition], "target")
    require(
        build["profile"] == "release"
        and build["opt_level"] == "3"
        and build["debug_assertions"] is False
        and build["fast_math"] is False,
        "build",
    )
    ref = REFERENCE[edition]
    require(
        record["reference_sha256"] == LIBRARIES[ref][probe.ARCH[system, machine]]["binary"],
        "Astropy C extension",
    )
    standard = record["enabled"]
    require(standard["edition"] == ("full" if edition == 7 else "timeseries"), "build edition")
    require(standard["timeseries_reference"] == ref, "time-series version")
    require(standard["platform"] == f"{system} {machine}", "installed host")
    versions = standard["versions"]
    require(
        versions["python"].startswith(py + ".")
        and versions["rastropy"] == VERSIONS[edition]
        and versions["astropy"] == ref
        and versions["numpy"] == ("2.4.6" if py == "3.11" else "2.5.5"),
        "versions",
    )
    for field in ("platform", "edition", "versions", "native_sha256", "timeseries_reference"):
        require(standard[field] == record["disabled"][field], "same installation")
    routes(standard, False)
    routes(record["disabled"], True)
    for field in ("unweighted", "weighted"):
        item = record[field]
        require(
            item["cases"] == 8192 and item["objectives"] == 2 and item["trials"] == 172808,
            "differential grid",
        )
        require(
            item["compared"] + item["no_fit"] == item["trials"]
            and 0 < item["delegated"] <= item["no_fit"] < item["compared"],
            "trial counts",
        )
    require(
        record["unweighted"]["seed"] == record["weighted"]["geometry"] == 3902026
        and record["weighted"]["seed"] == 4272026,
        "random seeds",
    )
    for value in (record["wheel_sha256"], standard["native_sha256"]):
        require(re.fullmatch(r"[0-9a-f]{64}", value), "binary digest")


def address(edition, filename, checksum, *, tags=TAGS):
    return f"{REPO}/releases/download/{tags[edition]}/{quote(filename)}#sha256={checksum}"


def assets(edition, entries, *, revision=REVISION, tags=TAGS, runs=RUNS):
    """Rebuild the public machine-readable manifest, wheel selectors and integrity list."""
    header = f"# Rastropy preview from {revision} with Astropy {REFERENCE[edition]}."
    lines = [header, "# Standard CPython 3.11–3.13 on Linux x86-64, Linux ARM64 or Apple Silicon."]
    if edition == 8:
        lines.append("# Time series only. Install separately from the full Astropy 7 build.")
    checks = []
    for item in entries:
        _, system, machine, _, _ = HOSTS[item["host"]]
        lines.append(
            f'rastropy[timeseries] @ {item["url"]} ; python_version == "{item["python"]}"'
            f' and sys_platform == "{system.lower()}" and platform_machine == "{machine}"'
        )
        checks.append(item["sha"] + "  " + item["name"])
    data = dict(tag=tags[edition], revision=revision, run=runs[edition], wheels=entries)
    files = {
        "timeseries.txt": ("\n".join(lines) + "\n").encode(),
        "builds.json": (json.dumps(data, indent=2, sort_keys=True) + "\n").encode(),
    }
    checks.extend(digest(raw) + "  " + leaf for leaf, raw in files.items())
    files["SHA256SUMS"] = ("\n".join(checks) + "\n").encode()
    return files


def validate(edition, row, raw, science=None):
    py, host = row["python"], row["host"]
    require(row["revision"] == REVISION and row["run"] == RUNS[edition], "revision and run")
    doc = json.loads(raw)
    inspect(edition, host, py, doc)
    require(row["routes"] == digest(raw) and row["sha"] == doc["wheel_sha256"], "job identity")
    require(
        row["name"] == doc["filename"] and row["native"] == doc["enabled"]["native_sha256"],
        "installed binary",
    )
    require(row["url"] == address(edition, row["name"], row["sha"]), "wheel URL")
    require(re.fullmatch(r"[a-f0-9]{64}", row["archive"]), "archive digest")
    require(
        type(row["passed"]) is int and row["passed"] == PASSED[edition][HOSTS[host][0]],
        "passing tests",
    )
    require(
        type(row["installed"]) is int and row["installed"] == INSTALLED[edition],
        "files checked against the wheel",
    )
    for id_field in ("id", "aid"):
        require(type(row[id_field]) is int and row[id_field] > 0, "job or artifact identity")
    if edition == 8:
        require(science is not None and digest(science) == row["science"], "science record")
        extra = json.loads(science)
        require(
            extra["engine"] == row["native"]
            and extra["wheel_sha256"] == row["sha"]
            and extra["wheel"] == row["name"]
            and extra["build"] == doc["build"]
            and extra["binary"] == doc["reference_sha256"],
            "science installation",
        )
        probe.verify(extra)
    else:
        require(science is None and "science" not in row, "full edition")
    return doc


def read(edition):
    public = ROOT / "docs/releases" / TAGS[edition]
    require(sha(public / "SHA256SUMS") == CHECKSUMS[edition], "published checksum list")
    entries = json.loads((public / "builds.json").read_bytes())["wheels"]
    require(
        [(x["python"], x["host"]) for x in entries] == [(p, h) for p in PYTHONS for h in HOSTS],
        "nine installations",
    )
    for k in ("id", "aid", "name", "archive", "routes", "sha", "native"):
        require(len({r[k] for r in entries}) == 9, "distinct " + k)
    for file, raw in assets(edition, entries).items():
        require(sha(public / file) == digest(raw), "release file " + file)
    out = {}
    for row in entries:
        stem = key(row["host"], row["python"])
        folder = HERE / str(edition)
        science = (folder / f"{stem}-science.json").read_bytes() if edition == 8 else None
        out[stem] = (row, validate(edition, row, (folder / f"{stem}.json").read_bytes(), science))
    return out


if __name__ == "__main__":
    for edition in TAGS:
        for stem, (row, _) in read(edition).items():
            print(edition, stem, row["passed"], row["native"])
