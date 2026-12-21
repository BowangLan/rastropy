"""Match the Astropy 8 preview archives, checksums and numerical comparison records."""

import hashlib
import json
from urllib.parse import quote

from docs.benchmarks.astropy8_replay import probe
from docs.benchmarks.development275.schedule import ROOT, require, sha

REVISION = "7e4200fdcb1056bed2cd7814596c1d9f76abee1f"
RUN = 50724058338
TAG = "timeseries8-20261221-7e4200f"
BASE = f"https://github.com/BowangLan/rastropy/releases/download/{TAG}"
INDEX = ROOT / "docs/releases" / TAG
HERE = INDEX.parents[1] / "benchmarks/astropy8_replay"
PYTHONS = ("3.11", "3.12", "3.13")
HOSTS = {
    "ubuntu-24.04": ("x86", "Linux", "x86_64", "manylinux_2_28_x86_64", "x86_64-unknown-linux-gnu"),
    "ubuntu-24.04-arm": (
        "arm",
        "Linux",
        "aarch64",
        "manylinux_2_28_aarch64",
        "aarch64-unknown-linux-gnu",
    ),
    "macos-15": ("apple", "Darwin", "arm64", "macosx_11_0_arm64", "aarch64-apple-darwin"),
}


def filename(wheel):
    return HOSTS[wheel["host"]][0] + wheel["python"].replace(".", "") + ".json"


def address(wheel):
    return f"{BASE}/{quote(wheel['name'])}#sha256={wheel['sha']}"


def requirements(wheels):
    lines = [
        "# Rastropy for Astropy 8.0.3. Bayesian Blocks and BoxLeastSquares.power only.",
        "# CPython 3.11–3.13 on Linux x86-64, Linux ARM64 or Apple Silicon.",
        f"# Git revision {REVISION}",
    ]
    for w in wheels:
        lines.append(
            f'rastropy[timeseries] @ {address(w)} ; python_version == "{w["python"]}"'
            f' and sys_platform == "{w["system"]}" and platform_machine == "{w["machine"]}"'
        )
    return ("\n".join(lines) + "\n").encode()


def checksums(wheels):
    lines = [w["sha"] + "  " + w["name"] for w in wheels]
    lines.append(hashlib.sha256(requirements(wheels)).hexdigest() + "  timeseries.txt")
    return ("\n".join(lines) + "\n").encode()


def check(wheel, record):
    """Admission applies separately to build jobs and downloaded installations."""
    label, system, machine, tag, target = HOSTS[wheel["host"]]
    py = wheel["python"]
    abi = "cp" + py.replace(".", "")
    name = f"rastropy-{probe.EDITION}-{abi}-{abi}-{tag}.whl"
    require(py in PYTHONS and wheel["platform"] == tag, "wheel tags")
    require(record["wheel"] == wheel["name"] == name, "wheel name")
    require(record["wheel_sha256"] == wheel["sha"] and wheel["url"] == address(wheel), "wheel URL")
    for value in (record["engine"], wheel["sha"], wheel["archive"]):
        require(len(value) == 64 and bytes.fromhex(value).hex() == value, "digest")
    require(wheel["machine"] == machine == record["machine"], "CPU")
    require(wheel["system"] == system.lower() and record["system"] == system, "OS")
    require(wheel["passed"] == (2113 if label == "x86" else 1539), "suite size")
    require(record["versions"]["python"].startswith(py + "."), "interpreter")
    build = record["build"]
    require(build["target"] == target and build["crate_version"] == probe.EDITION, "target")
    require(build["profile"] == "release" and build["opt_level"] == "3", "release")
    require(not build["fast_math"] and not build["debug_assertions"], "build flags")
    probe.verify(record)


def catalog():
    info = json.loads((INDEX / "builds.json").read_bytes())
    require((info["tag"], info["revision"], info["run"]) == (TAG, REVISION, RUN), "release")
    wheels = info["wheels"]
    require(len(wheels) == 9, "wheel count")
    require(
        {(w["host"], w["python"]) for w in wheels} == {(h, p) for h in HOSTS for p in PYTHONS},
        "host and interpreter coverage",
    )
    for key in ("id", "aid", "archive", "name", "sha"):
        require(len({w[key] for w in wheels}) == 9, "distinct " + key)
    require((INDEX / "timeseries.txt").read_bytes() == requirements(wheels), "requirements")
    require((INDEX / "SHA256SUMS").read_bytes() == checksums(wheels), "file digests")
    return wheels


def records():
    for w in catalog():
        path = HERE / filename(w)
        require(sha(path) == w["probe"], "numerical comparison record")
        record = json.loads(path.read_bytes())
        check(w, record)
        yield w, record


if __name__ == "__main__":
    for wheel, result in records():
        print(filename(wheel), wheel["passed"], "passed", result["infrared"]["result"]["counts"])
