"""Rebuild single-setting comparisons from the public and local stock jobs."""

import base64
import itertools
from copy import deepcopy

import numpy as np
from analyze import earlier
from blas_probe import FLAGS, SELF, canonical, sha
from check_replays import difference, stock, verify
from protocol import HERE, prior, require

from docs.benchmarks.development275.schedule import ENV

REVISION = "34428c854388aca6f09bf3a87863d6b74adf8a8e"
JOBS = {
    "local": "eccff7fa69a8f2dd2db51a45fc048aa326e7a546012fc0538c9b498c08bd51c5",
    "a": "c5a2a5e040bfdd83852d05681f1f4f6284e216d6e1e1bd9a19173f85fc32361d",
    "b": "d28e4531db07f0c6ee1d4253faa886356b0fe25f3c58e2c204a860c87f3ae148",
}
LIBRARIES = {
    "numpy": "05c9f9eb89ee68a4b9d673184fa91c99587e736392c0c2d49180a8aa5303d080",
    "scipy": "8fb864c29cac4b25f6e2c139491ea96f2724dde42d51394f84e9c4a622e34790",
}
FACTORS = ("NumPy BLAS", "SciPy BLAS", "NumPy dispatch")


def validate(data, known):
    """Check the complete factorial design available on this machine."""
    records = data["records"]
    baseline = records["000"]
    native = baseline["info"]
    host = baseline["host"]
    require(
        host["revision"] == REVISION
        and host["model"]
        and host["platform"].startswith("Linux")
        and host["python"] == "3.12.16"
        and len(host["cpus"]) == 1
        and host["environment"] == ENV
        and host["schedule"] == sha((prior.PREVIOUS / "schedule.py").read_bytes()),
        "stock runtime",
    )
    for pkg, digest in LIBRARIES.items():
        require(native[pkg]["library"] == digest and native[pkg]["core"], "BLAS library")
    require("X86_V3" in native["features"], "dispatch level")
    higher = [f for f in FLAGS if f in native["features"]]
    require(set(native["features"]) == {"X86_V3", *higher}, "default CPU features")
    options = ["0" if native[p]["core"] == "Haswell" else "01" for p in LIBRARIES]
    options.append("01" if higher else "0")
    require(set(records) == {"".join(t) for t in itertools.product(*options)}, "incomplete sweep")

    reference = stock(HERE / "lens.json")
    vectors = dict(known)
    for key, encoded in data["unseen"].items():
        raw = base64.b64decode(encoded, validate=True)
        require(sha(raw) == key and key not in vectors and len(raw) == 80000, "unseen vector")
        vectors[key] = np.frombuffer(raw, dtype="<f8")
        require(np.isfinite(vectors[key]).all() and (vectors[key] < 0).all(), "unexpected values")
    require(
        set(data["unseen"]) == {r["logp"] for r in records.values()} - known.keys(), "unused data"
    )

    for tag, record in records.items():
        expected = deepcopy(native)
        for name, code in zip(LIBRARIES, tag[:2], strict=True):
            if code == "1":
                expected[name]["core"] = "Haswell"
        if tag[2] == "1":
            expected["features"] = ["X86_V3"]
        require(
            record["tag"] == tag
            and record["info"] == expected
            and record["disabled"] == (",".join(higher) if tag[2] == "1" else "")
            and record["source"] == sha(SELF.read_bytes())
            and record["host"] == host
            and record["versions"] == earlier.VERSIONS
            and record["notebook"] == prior.NOTEBOOK,
            "configuration",
        )
        result = deepcopy(reference["result"])
        result["logp"]["sha256_c"] = record["logp"]
        require(
            record["logp"] in vectors
            and record["trace"] == reference["trace"]
            and record["result"] == sha(canonical(result)),
            "non-logp observations",
        )
    return {tag: vectors[record["logp"]] for tag, record in records.items()}


def contrasts(vectors):
    for tag, vector in sorted(vectors.items()):
        for i, factor in enumerate(FACTORS):
            other = tag[:i] + "1" + tag[i + 1 :]
            if tag[i] == "0" and other in vectors:
                yield factor, tag, other, difference(vector, vectors[other])


def check_faults(data, known):
    cases = [
        (("tag",), "100"),
        (("info", "numpy", "library"), "a" * 64),
        (("info", "scipy", "library"), "b" * 64),
        (("disabled",), "X86_V4"),
        (("host", "environment", "OMP_NUM_THREADS"), "2"),
        (("result",), "0" * 64),
        (("trace", "digest"), "1" * 64),
        (("logp",), "7" * 64),
    ]
    for path, value in cases:
        changed = deepcopy(data)
        part = changed["records"]["000"]
        for k in path[:-1]:
            part = part[k]
        require(part[path[-1]] != value, "ineffective mutation")
        part[path[-1]] = value
        try:
            validate(changed, known)
        except ValueError:
            continue
        raise AssertionError("accepted altered stock job")
    return len(cases)


def confirm(results, known):
    first, second = [
        known[stock(path / "lens.json")["result"]["logp"]["sha256_c"]]
        for path in (prior.HERE, HERE)
    ]
    vectors = results["b"]
    require(len(vectors) == 8 and len(set(v.tobytes() for v in vectors.values())) == 6, "coverage")
    for observed in (results["local"]["000"], results["a"]["000"], vectors["110"], vectors["111"]):
        require(observed.tobytes() == first.tobytes(), "earlier stock vector")
    require(vectors["000"].tobytes() == second.tobytes(), "later stock vector")

    expected = {
        "NumPy BLAS": ([3382, 3383, 3397, 3398], [2, 2, 2, 2]),
        "SciPy BLAS": ([30, 30, 30, 30], [1, 1, 1, 1]),
        "NumPy dispatch": ([0, 0, 1, 1], [0, 0, 1, 1]),
    }
    for name, (counts, steps) in expected.items():
        comparisons = [d for factor, _, _, d in contrasts(vectors) if factor == name]
        require(sorted(c["changed"] for c in comparisons) == counts, "changed values")
        require(sorted(c["max_steps"] for c in comparisons) == steps, "maximum distance")
    middle = vectors["100"]
    shared = (second != middle) & (middle != first)
    require(
        np.count_nonzero(second != middle) == 3382
        and np.count_nonzero(shared) == 10
        and np.count_nonzero(shared & (second == first)) == 9,
        "overlap on path 000 to 100 to 110",
    )
    print("Both historical stock vectors reproduced on one host")


if __name__ == "__main__":
    known = verify()
    results = {}
    for label, checksum in JOBS.items():
        path = HERE / f"blas-{label}.json"
        require(sha(path.read_bytes()) == checksum, "stock sweep checksum")
        records = earlier.read(path)
        result = results[label] = validate(records, known)
        print(
            label, len(result), "stock replays,", check_faults(records, known), "rejected mutations"
        )
        for factor, left, right, change in contrasts(result):
            print(left, right, factor, change)
    confirm(results, known)
