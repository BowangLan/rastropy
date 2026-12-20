"""Check publication integrity, instrumentation and parity, and reject corrupt records."""

import argparse
import copy
import hashlib
import json
import re
import subprocess

from docs.benchmarks.development275.schedule import ENV, ROOT, orders, require, sha
from docs.benchmarks.development357.run import ARMS, BATCH, CLOCKS, HERE, INPUTS, SOURCES

REVISION = "aa2632ff63c7d8a478654dea076966a140dd71b5"
RETRY = "1b5551341a6c76c300ec404bdcf28899a3c551b3"
RAW = {
    "medium": "97e2d696ed6fdd322c17f708e5f2560ae447d16b61dfd950651f3bc1f0b717da",
    "large": "de60d6cc8b65b1d673ea2f9c11b5416e4cc1fcec6f7a05550e166816340edf94",
    "super": "f3232db595f2a8dc9737d23e7f8ab2808fa1226a85f2315049ab4e87289447fb",
}
# Independently obtained from the local catalog runs, in addition to the
# per-visit comparison on each hosted runner.
EXPECTED = {
    "medium": (
        431105,
        "e97f2fcb451ea0204b59d12510b40965cba7d920e053b4ccc488f703c43c288f",
        "5172e47b55886f95e4c1dae4b859e6e7b05f2138cb1aec20328584140ce8015e",
    ),
    "large": (
        675502,
        "aa5fd4d03bc0b1745fe2b161631017c8fb5e27346883473ff762dc042f121541",
        "f7e842fd34f024f82f1b53fa0ce8fd99b0b4c3cd8d7aa719b9d1103a692cae3e",
    ),
    "super": (
        1155658,
        "52e98523e5cae898ece84bca3a40dbc8a287a36842c2605ed21e6573de821097",
        "0f426abeb70f995fd2d58f4886229d83e88aa9205166c256cd130b87ff22b982",
    ),
}


def digest(s):
    return isinstance(s, str) and re.fullmatch("[a-f0-9]{64}", s)


def verify(doc, tier):
    require(doc["input"] == list(INPUTS[tier]) and doc["tier"] == tier, "catalog")
    require(doc["batch"] == BATCH == 8, "batch")
    require((doc["astropy"], doc["numpy"]) == ("7.2.4", "2.5.5"), "dependencies")
    require(all(digest(doc[s]) for s in ("wheel", "binary")), "wheel")
    info = doc["host"]
    rev = RETRY if tier == "super" else REVISION
    require(info["revision"] == rev and info["python"] == "3.12.16", "revision")
    require(info["environment"] == ENV and len(info["cpus"]) == 1 and info["model"], "host")
    require(
        set(doc["sources"]) == set(SOURCES) and all(digest(x) for x in doc["sources"].values()),
        "manifest",
    )
    require(info["schedule"] == doc["sources"]["../development275/schedule.py"], "schedule source")
    n, pixels, files = EXPECTED[tier]
    require(doc["oracle"] == dict(accepted=n, pixels=pixels), "histogram")
    checks = doc["rounds"][0][0]["checks"]
    require(
        set(checks) == {"accepted", "pixels", "files", "source", "strip", "primary"}
        and all(digest(v) for k, v in checks.items() if k != "accepted")
        and (checks["accepted"], checks["pixels"], checks["files"]) == EXPECTED[tier],
        "products",
    )
    schedule = [list(ARMS), *orders(ARMS, 5)]
    require(len(doc["rounds"]) == len(schedule), "round count")
    rss = dict.fromkeys(ARMS, 0)
    for i, (visits, arms) in enumerate(zip(doc["rounds"], schedule, strict=True)):
        require([r["arm"] for r in visits] == arms, "order")
        for a, r in zip(arms, visits, strict=True):
            require(r["checks"] == checks, "output mismatch")
            clocks = r["clocks"]
            require(
                set(clocks) == set(CLOCKS)
                and all(
                    len(pair) == 2 and all(type(t) is int and t > 0 for t in pair)
                    for pair in clocks.values()
                ),
                "timing",
            )
            require(type(r["peak_kib"]) is int and r["peak_kib"] >= max(1, rss[a]), "RSS")
            rss[a] = r["peak_kib"]
            calls = {}
            if not i and a in ARMS[2:]:
                calls["fits.Header.copy/rust/shallow cards"] = BATCH + 20
                if a == "both":
                    calls["fits.Header.strip/rust/structural"] = 2 * BATCH + 20
            require(r["dispatch"] == calls, "native routing")


def corruptions(doc, tier):
    for path, value in (
        (("rounds", 1, 0, "clocks", "maps", 0), 0),
        (("rounds", 0, 3, "dispatch"), {}),
        (("rounds", 0, 0, "checks", "files"), "0" * 64),
        (("rounds", 20, 1, "checks", "strip"), "0" * 64),
        (("rounds", 4), []),
        (("oracle", "accepted"), 0),
        (("host", "cpus"), [0, 1]),
    ):
        mutant = copy.deepcopy(doc)
        parent = mutant
        for key in path[:-1]:
            parent = parent[key]
        parent[path[-1]] = value
        try:
            verify(mutant, tier)
        except ValueError:
            continue
        raise AssertionError(path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--git", action="store_true", help="also check input sources at measured commit"
    )
    args = parser.parse_args()
    manifest = None
    for tier in INPUTS:
        path = HERE / f"{tier}.json"
        require(sha(path) == RAW[tier], "raw log digest")
        doc = json.loads(path.read_bytes())
        verify(doc, tier)
        corruptions(doc, tier)
        shared = {k: v for k, v in doc["sources"].items() if k != "measure.sh"}
        if manifest is None:
            manifest = shared
        require(manifest == shared, "source drift")
        if args.git:
            revision = doc["host"]["revision"]
            for name, expected in doc["sources"].items():
                rel = (HERE / name).resolve().relative_to(ROOT)
                body = subprocess.check_output(["git", "show", f"{revision}:{rel}"], cwd=ROOT)
                require(hashlib.sha256(body).hexdigest() == expected, "git source " + name)
        print(tier, "84 visits verified, 7 corruptions rejected")
    if args.git:
        subprocess.run(
            [
                "git",
                "diff",
                "--exit-code",
                REVISION,
                RETRY,
                "--",
                "src",
                "rust",
                "benchmarks",
                "examples",
                "pyproject.toml",
                "uv.lock",
                "Cargo.toml",
                "Cargo.lock",
                "build.rs",
            ],
            cwd=ROOT,
            check=True,
        )


if __name__ == "__main__":
    main()
