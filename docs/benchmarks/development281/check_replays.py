"""Reconstruct and verify every supplementary notebook vector and its provenance."""

import argparse
import base64
import hashlib
from pathlib import Path

import numpy as np
from analyze import WRAPPERS, earlier
from protocol import HERE, dispatch, prior, require, sha

from docs.benchmarks.development275.schedule import ENV

REVISION = "e05f65c2374b59a1a5366fcf74a0d57f2b24f0ff"
CHECKSUM = "72acee6a8d9b4921cff3d6087b512f6e83b1d44d6e69a34676cf2a22a3de90cb"
PATH = HERE / "replays.json"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def stock(path):
    return earlier.read(path)["rounds"][0]["entries"]["stock"]["rows"]["notebook"]


def pack(paths):
    records = {}
    vectors = {}
    for path in paths:
        value = earlier.read(path)
        key = value["measurement"]["logp"]["sha256_c"]
        encoded = value.pop("array")
        require(key not in vectors or vectors[key] == encoded, "inconsistent reconstruction")
        vectors[key] = encoded
        require(path.stem not in records, "key collision")
        records[path.stem] = dict(sha256=sha(path), record=value)
    PATH.write_bytes(prior.canonical(dict(records=records, vectors=vectors)) + b"\n")


def signature(row):
    result = dict(row)
    output = dict(result["logp"])
    key = output.pop("sha256_c")
    result["logp"] = output
    return result, key


def difference(left, right):
    require(np.isfinite(left).all() and np.isfinite(right).all(), "nonfinite probability")
    require((left < 0).all() and (right < 0).all(), "negative values needed for bit ordering")
    delta = np.abs(left - right)
    steps = np.abs(left.view("<i8") - right.view("<i8"))
    return dict(
        changed=int(np.count_nonzero(delta)),
        max_abs=float(delta.max()),
        max_steps=int(steps.max()),
        first_max=int(delta.argmax()),
    )


def verify(*, published=True):
    if published:
        require(sha(PATH) == CHECKSUM, "replay archive integrity")
    obj = earlier.read(PATH)
    old = stock(prior.HERE / "lens.json")
    current = stock(HERE / "lens.json")
    expected, first = signature(old["result"])
    other, second = signature(current["result"])
    require(
        expected == other and first != second and old["trace"] == current["trace"], "stock results"
    )
    arrays = {}
    for key, payload in obj["vectors"].items():
        raw = base64.b64decode(payload, validate=True)
        require(digest(raw) == key and len(raw) == 80000, "array bytes")
        arrays[key] = np.frombuffer(raw, dtype="<f8")
    labels = {f"host-{host}-{arm}" for host in "ab" for arm in ("stock", "current", "limited")}
    require(set(obj["records"]) == labels | {"local"}, "complete replay matrix")
    require(first in arrays and second in arrays and len(arrays) == 3, "both historical vectors")
    records = {}
    for label, item in obj["records"].items():
        r = item["record"]
        result, key = signature(r["measurement"])
        require(r["tag"] == label.split("-")[-1], "worker tag")
        if not label.endswith("-limited"):
            require(
                key == (first if label == "local" else second) and not r["disabled"],
                "default replay",
            )
        require(result == expected and r["trace"] == old["trace"], "additional outcome difference")
        full = dict(r, array=obj["vectors"][key])
        require(digest(prior.canonical(full) + b"\n") == item["sha256"], "worker record")
        host = r["host"]
        require(
            host["revision"] == REVISION
            and host["environment"] == ENV
            and len(host["cpus"]) == 1
            and r["source"] == sha(HERE / "recover.py")
            and r["versions"] == earlier.VERSIONS
            and r["notebook"] == prior.NOTEBOOK,
            "replay provenance",
        )
        arm = "stock" if label.endswith("-stock") else "current"
        require(r["arm"] == arm and r["calls"] == dispatch("lens", 17940, arm), "dispatch")
        if arm == "stock":
            require(r["build"] is None, "unmodified stock")
        else:
            require(
                r["build"]["wrappers"] == WRAPPERS and earlier.digest(r["build"]["native"]),
                "native build",
            )
        records[label] = r
        print(label, host["model"], r["features"], key[:12])
    for label, r in records.items():
        if label.endswith("-stock"):
            twin = records[label.removesuffix("stock") + "current"]
            for k in ("measurement", "trace", "host", "versions", "disabled", "features"):
                require(r[k] == twin[k], "same-host difference in " + k)
        if label.endswith("-limited"):
            twin = records[label.removesuffix("limited") + "current"]
            require(
                r["host"] == twin["host"]
                and r["build"] == twin["build"]
                and r["features"] == ["X86_V3"]
                and set(r["disabled"].split(",")) == set(twin["features"]) - set(r["features"]),
                "CPU control",
            )
            delta = difference(arrays[second], arrays[r["measurement"]["logp"]["sha256_c"]])
            require(
                delta == dict(changed=1, max_abs=2**-47, max_steps=1, first_max=4356),
                "CPU control difference",
            )
            print(label, delta)
    delta = difference(arrays[first], arrays[second])
    require(
        delta == dict(changed=3393, max_abs=2**-46, max_steps=2, first_max=15),
        "difference between archived vectors",
    )
    print("Difference between archived vectors", delta)
    return arrays


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", nargs="+", type=Path)
    args = parser.parse_args()
    if args.pack:
        pack(args.pack)
        print("Archive", sha(PATH))
    verify(published=not args.pack)
