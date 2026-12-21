"""Check the independent reference, two compiler modes, native tests and project inputs."""

import argparse
import json
import re
import subprocess
from pathlib import Path

from docs.benchmarks.bls_dispatch import study as s
from docs.benchmarks.bls_wide import verify as pilot
from docs.benchmarks.development275.schedule import ENV, ROOT, host, require, sha
from docs.benchmarks.eclipse_grid.study import canonical, digest

NATIVE = "bls::unit::wide::tests::weighted_dispatch_only"
FILES = ("hardware.json", "native.txt", "stock.json", "standard.json", "counted.json")
EXTRA = (
    "docs/benchmarks/bls_dispatch/study.py",
    "docs/benchmarks/bls_dispatch/record.py",
    "docs/benchmarks/bls_dispatch/worker.py",
    "docs/benchmarks/bls_dispatch/verify.sh",
    "docs/benchmarks/bls_dispatch/METHOD.md",
    "docs/benchmarks/bls_wide/verify.py",
    "docs/benchmarks/bls_wide/evidence/host0/cases00.json.xz",
    "docs/benchmarks/eclipse_selection/audit.py",
    "docs/benchmarks/eclipse_selection/completion/prefix.py",
    "docs/benchmarks/eclipse_selection/verify.py",
    "docs/benchmarks/bls_screen/bounds.py",
    "docs/benchmarks/bls_screen/stress.py",
    "docs/benchmarks/snr_screen/stress.py",
    "docs/benchmarks/weighted_bls/stress.py",
    "scripts/check_preview_routes.py",
    ".github/workflows/bls-dispatch.yml",
)


def sources(revision=None):
    paths = tuple(dict.fromkeys((*s.pilot.FILES, *EXTRA)))
    if revision:
        raw = subprocess.check_output(
            ["git", "ls-tree", "-r", "--name-only", revision, "rust/src", "src/rastropy"],
            cwd=ROOT,
            text=True,
        )
    else:
        raw = subprocess.check_output(
            ["git", "ls-files", "rust/src", "src/rastropy"], cwd=ROOT, text=True
        )
    package = [k for k in raw.splitlines() if k.endswith((".rs", ".py"))]
    require({"src/rastropy/_bls_scope.py", "rust/src/bls/unit/wide.rs"} <= set(package), "sources")
    if revision:
        items = s.pilot.git_sources(revision, paths, package)
    else:
        items = {k: sha(ROOT / k) for k in (*paths, *package)}
    return dict(count=len(items), sha256=digest(canonical(items)))


def validate(directory, doc, *, revision, run, code):
    require(
        set(doc) == {"host", "source", "status", "native_tests", "files", "wide"}, "record fields"
    )
    require(doc["source"] == code, "source inventory")
    payload = {p: (directory / p).read_bytes() for p in FILES}
    require(doc["files"] == {p: digest(b) for p, b in payload.items()}, "payload identity")
    hardware = json.loads(payload["hardware.json"])
    require(
        doc["status"] == hardware
        and payload["hardware.json"] == canonical(hardware) + b"\n"
        and hardware["run"] == run
        and hardware["attempt"] == ("1" if run else None),
        "allocation",
    )
    chip = hardware["hardware"]
    capable = set(chip["flags"]) == s.pilot.FEATURES
    require(
        set(chip["flags"]) <= s.pilot.FEATURES and chip["eligible"] is capable,
        "processor capabilities",
    )
    h = doc["host"]
    require(h["model"] in chip["models"] and h["revision"] == revision, "executing host")
    require(
        h["environment"] == ENV
        and len(h["cpus"]) == 1
        and h["python"] == "3.12.16"
        and h["platform"].startswith("Linux-")
        and "x86_64" in h["platform"],
        "pinned CPU",
    )
    native = payload["native.txt"]
    require(
        doc["native_tests"] == pilot.native(native) and NATIVE.encode() + b" ... ok\n" in native,
        "Rust kernel checks",
    )
    reports = []
    for mode in s.MODES:
        raw = payload[mode + ".json"]
        data = json.loads(raw)
        require(raw == canonical(data) + b"\n", "canonical " + mode)
        reports.append(data)
    count = s.reconcile(reports, capable)
    require(doc["wide"] == count == (1_078_364 if capable else 0), "weighted trials")
    return reports


def collect(directory, revision=None):
    target = directory / "result.json"
    hardware = s.pilot.public_status()
    require(
        canonical(hardware) + b"\n" == (directory / "hardware.json").read_bytes(), "machine change"
    )
    doc = dict(
        host=host(),
        status=hardware,
        source=sources(),
        native_tests=pilot.native((directory / "native.txt").read_bytes()),
        files={f: sha(directory / f) for f in FILES},
        wide=1_078_364 if hardware["hardware"]["eligible"] else 0,
    )
    if revision is None:
        require(hardware["run"] is None, "hosted run needs a source revision")
    else:
        require(re.fullmatch("[0-9a-f]{40}", revision), "full revision")
    validate(
        directory,
        doc,
        revision=revision or doc["host"]["revision"],
        run=hardware["run"],
        code=sources(revision) if revision else doc["source"],
    )
    with target.open("xb") as out:
        out.write(canonical(doc) + b"\n")
    print("BLS_DISPATCH_SHA256", sha(target))
    print("wide", doc["wide"], "of", 2_162_688, "periods")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    cli.add_argument("--revision")
    collect(**vars(cli.parse_args()))
