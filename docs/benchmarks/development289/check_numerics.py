"""Check the untimed observations and quantify only same-host dispatch changes."""

import hashlib
from itertools import combinations, product

import numpy as np
from study import CASES, require
from verify import ENV, digest, pinned

from docs.benchmarks.development281.blas_probe import FLAGS

SCANS = set(CASES) - {"notebook"}
REVISION = "2e5413ab0b78970aca96b2d6ae1eb118569faa83"
STEPS = ("factor", "white", "queries", "raw", "logp")
PROFILES = (("2.4.6", "1.17.1"), ("2.5.5", "1.18.1"))


def sha(array):
    return hashlib.sha256(array.tobytes()).hexdigest()


def check_versions(local):
    versions = pinned("profiles")
    require(len(versions) == 4 and len({r["binary"] for r in versions}) == 1, "build count")
    expected = list(product(("1.14.0", "1.14.1"), PROFILES))
    for item, (api, (numpy, scipy)) in zip(versions, expected, strict=True):
        require(item["versions"] == ["7.2.4", api, numpy, scipy], "versions")
        require(digest(item["binary"]) and item["observations"].keys() == SCANS, "identity")
        name = "log_likelihood" if api == "1.14.1" else "logLikelihood"
        prefix = "lenstronomy.KDELikelihood." + name
        for task, obs in item["observations"].items():
            require(obs["method"] == name and obs["grid"] == local[task]["grid"], "installed grid")
            require(
                obs["calls"]
                == {
                    "cosmology.FLRW.hubble_distance:astropy:first access": 1,
                    "cosmology.FLRW.hubble_distance:rust:": 31,
                    "cosmology.FlatLambdaCDM.__init__:astropy:first model": 1,
                    "cosmology.FlatLambdaCDM.__init__:rust:flat model": 31,
                    prefix + ":rust:prepare": 1,
                    prefix + ":rust:reuse": 31,
                },
                "dispatch",
            )


def verify(job, stock):
    source = job["records"]["000"]
    host = source["host"]
    require(
        host["revision"] == REVISION
        and host["environment"] == ENV
        and host["python"] == "3.12.16"
        and len(host["cpus"]) == 1,
        "runtime",
    )
    info = source["info"]
    options = ["0" if info[p]["core"] == "Haswell" else "01" for p in ("numpy", "scipy")]
    options.append("01" if set(info["features"]).intersection(FLAGS) else "0")
    keys = {"".join(c) for c in product(*options)}
    require(keys == job["records"].keys(), "settings")
    grids = set()
    for key, row in job["records"].items():
        require(row["host"] == host and row["tasks"].keys() == SCANS, "coverage")
        for pkg, flag in zip(("numpy", "scipy"), key[:2], strict=True):
            actual = row["info"][pkg]
            expected = info[pkg].copy()
            if flag == "1":
                expected["core"] = "Haswell"
            require(actual == expected and digest(actual["library"]), "library")
        features = info["features"] if key[2] == "0" else ["X86_V3"]
        require(row["info"]["features"] == features, "dispatch")
        for task, v in row["tasks"].items():
            grids.add(v["grid"])
            x = np.array(job["grids"][v["grid"]], dtype="<f8")
            require(x.shape == (32, 4) and np.isfinite(x).all(), "shape")
            require(sha(x) == v["grid"] and sha(x[:, 3]) == v["logp"], "grid")
            require(all(digest(v[k]) for k in STEPS), "intermediate identities")
            require(x[:, :3].tobytes() == stock[task][:, :3].tobytes(), "distances")
    require(grids == job["grids"].keys(), "unreferenced grid")


def main():
    stock = {
        t: np.array(pinned(t)["rounds"][0]["entries"]["stock"]["result"]["values"], dtype="<f8")
        for t in SCANS
    }
    jobs = {name: pinned("dispatch-" + name) for name in ("local", "a", "b")}
    local = jobs["local"]["records"]["000"]["tasks"]
    check_versions(local)
    public = jobs["b"]["records"]
    for name, job in jobs.items():
        verify(job, stock)
        for tag, row in job["records"].items():
            for pkg in ("numpy", "scipy"):
                require(
                    row["info"][pkg]["library"] == public["000"]["info"][pkg]["library"],
                    "different OpenBLAS binaries",
                )
        for a, b in combinations(job["records"], 2):
            changed = [i for i, (x, y) in enumerate(zip(a, b, strict=True)) if x != y]
            if len(changed) != 1:
                continue
            x, y = [job["records"][k]["tasks"] for k in (a, b)]
            for t in SCANS:
                different = {s for s in STEPS if x[t][s] != y[t][s]}
                if changed == [0]:
                    require(different == set(STEPS), "NumPy BLAS effect")
                if changed == [1]:
                    require(
                        "factor" not in different and {"white", "raw", "logp"} <= different,
                        "SciPy BLAS effect",
                    )
                if changed == [2]:
                    expected = set(STEPS) if t == "super" and a.startswith("1") else set()
                    require(different == expected, "NumPy dispatch effect")
    require(len(public) == 8, "incomplete public factorial")
    require(jobs["a"]["records"]["000"]["tasks"] == local, "independent stock match")
    require(public["111"]["tasks"] == local, "fully restricted reproduction")
    expected_errors = {"medium": (25, 3), "large": (28, 12), "super": (32, 11)}
    for t in sorted(SCANS):
        x = np.array(jobs["local"]["grids"][local[t]["grid"]], dtype="<f8")
        y = stock[t]
        require(sha(y) == public["000"]["tasks"][t]["grid"], "default stock reproduction")
        require((x[:, 3] < 0).all() and (y[:, 3] < 0).all(), "logp signs")
        steps = abs(x[:, 3].view("<i8") - y[:, 3].view("<i8"))
        require(((steps > 0).sum(), steps.max()) == expected_errors[t], "stock differences")
        print(
            t,
            "changed",
            int((steps > 0).sum()),
            "max error",
            abs(x - y).max(),
            "steps",
            steps.max(),
        )
    print("Verified 12 installed comparisons and 10 stock configurations across three hosts")


if __name__ == "__main__":
    main()
