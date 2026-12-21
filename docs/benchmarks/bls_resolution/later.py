"""Freeze later observations independently of every measured peak and period label."""

import argparse
import csv
import io
import json
import lzma
import math
from collections import Counter
from pathlib import Path

import numpy as np

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.eclipse_grid.study import digest
from docs.benchmarks.eclipse_selection.phases import prediction
from docs.benchmarks.eclipse_selection.sample import later
from docs.benchmarks.keller_sample import archive

HERE = Path(__file__).resolve().parent
EARLY = "3b4e7f768d45b3c8fa66121d233309a266e78191d2504502cac74b32892e839e"
INPUT = "395bbe536913565d31189f2c044369943e9f7f85ea9be6d1d1fd03ec310e0d96"
FROZEN = HERE / "later.csv.xz"
MANIFEST = HERE / "selection.json"
SELECTION = "27304a1b63da8c52655f46a2179379a9127df297e1e8c8a508d5eed31f2380f2"


def valid(row):
    try:
        return (
            all(math.isfinite(float(row[k])) for k in ("hjd", "mag", "magerr", "mjd"))
            and float(row["magerr"]) > 0
        )
    except (ValueError, TypeError):
        return False


def selected(raw, *, window=later):
    """Discard entire duplicate groups, including neighbors of invalid magnitudes."""
    period = [r for r in raw if window(r)]
    exposures = Counter(int(r["expid"]) for r in period)
    times = Counter(float(r["hjd"]) for r in period)
    counts = Counter()
    used = []
    for r in period:
        if exposures[int(r["expid"])] > 1:
            counts["exposure"] += 1
        elif times[float(r["hjd"])] > 1:
            counts["time"] += 1
        elif not valid(r):
            counts["invalid"] += 1
        else:
            used.append(r)
    used.sort(key=lambda r: float(r["hjd"]))
    require(
        all(float(a["hjd"]) < float(b["hjd"]) for a, b in zip(used, used[1:], strict=False)),
        "time order",
    )
    status = "eligible"
    if len(used) < 10:
        status = "too few"
    elif not any(r["filtercode"] == "zr" for r in used):
        status = "no r"
    return used, dict(
        window=len(period),
        duplicate_exposure=counts["exposure"],
        duplicate_time=counts["time"],
        invalid=counts["invalid"],
        used=len(used),
        filters=dict(Counter(r["filtercode"] for r in used)),
        nonzero_flags=sum(int(r["catflags"]) != 0 for r in used),
        status=status,
    )


def extract(folder):
    """Require the exact bytes of the original responses and early extract."""
    path = archive.HERE / "provenance.json"
    require(sha(path) == INPUT and sha(archive.HERE / "epochs.csv") == EARLY, "input provenance")
    raw = json.loads(path.read_bytes())
    early, info = archive.normalize(folder)
    require(info == raw and digest(early) == EARLY, "responses or early photometry changed")
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=archive.FIELDS, lineterminator="\n")
    writer.writeheader()
    report = {}
    for name, origin in info.items():
        payload = (folder / (name + ".csv")).read_bytes()
        require(digest(payload) == origin["sha256"], name)
        used, report[name] = selected(csv.DictReader(io.StringIO(payload.decode("ascii"))))
        for r in used:
            writer.writerow({"name": name, **{k: r[k] for k in archive.FIELDS[1:]}})
    data = out.getvalue().encode("ascii")
    return data, dict(inputs=INPUT, early=EARLY, extracted=digest(data), stars=report)


def groups(data):
    result = {entry["name"]: [] for entry in archive.catalog()}
    reader = csv.DictReader(io.StringIO(data.decode("ascii")))
    require(reader.fieldnames == list(archive.FIELDS), "fields")
    for r in reader:
        result[r["name"]].append(r)
    return result


def observations():
    require(sha(MANIFEST) == SELECTION, "later selection")
    meta = json.loads(MANIFEST.read_bytes())
    require(meta["inputs"] == INPUT == sha(archive.HERE / "provenance.json"), "raw records")
    require(meta["early"] == EARLY == sha(archive.HERE / "epochs.csv"), "early observations")
    data = lzma.decompress(FROZEN.read_bytes())
    require(digest(data) == meta["extracted"], "later observations")
    early = groups((archive.HERE / "epochs.csv").read_bytes())
    late = groups(data)
    require(early.keys() == late.keys() == meta["stars"].keys(), "target inventory")
    for name, rows in late.items():
        old = early[name]
        selected_rows, counts = selected(rows)
        original = meta["stars"][name]
        for k in ("used", "filters", "nonzero_flags", "status"):
            require(counts[k] == original[k], f"{name} {k}")
        removed = sum(original[k] for k in ("duplicate_exposure", "duplicate_time", "invalid"))
        require(original["window"] == len(rows) + removed, "flow counts")
        require(selected_rows == rows, "outside selection or unordered")
        require({r["expid"] for r in rows}.isdisjoint(r["expid"] for r in old), "exposure overlap")
        require(all(float(old[-1]["hjd"]) < float(r["hjd"]) for r in rows), "time overlap")
    return early, late, meta["stars"]


def aligned(rows, origin):
    """Convert HJD to discovery time and keep larger magnitudes for fainter observations."""
    t, mag = (np.array([float(r[key]) for r in rows]) for key in ("hjd", "mag"))
    band = np.array([r["filtercode"] for r in rows])
    require("zr" in band, "missing r")
    ref = np.median(mag[band == "zr"])
    for b in np.unique(band):
        take = band == b
        mag[take] += ref - np.median(mag[take])
    return t - float(origin), mag


def supported(fraction):
    """Compare an exact interval length with 0.05 / (3 densities × 33 stars)."""
    area, circumference = map(int, fraction)
    require(0 <= area <= circumference and circumference > 0, "phase lengths")
    return 1980 * area <= circumference


def assess(t, mag, fit, status="eligible"):
    """No optimization or best-of-ties choice on the later photometry."""
    if status != "eligible" or not 0 < fit["duration"] < fit["days"]:
        reason = status if status != "eligible" else "duration"
        return dict(n=len(t), inside=None, centered=None, tail=None, supported=False, reason=reason)
    test = prediction(t, mag, fit)
    # The earlier study uses 64 tests. Its tail area remains applicable here.
    test["supported"] = "fraction" in test and supported(test["fraction"])
    m = test["inside"]
    if min(m, test["n"] - m) < 5:
        reason = "coverage"
    elif test["centered"] <= 0:
        reason = "direction"
    else:
        reason = "supported" if test["supported"] else "phase fraction"
    return dict(**test, reason=reason)


def summary():
    _, _, stars = observations()
    n = Counter(r["status"] for r in stars.values())
    print(dict(n))
    for k in ("window", "duplicate_exposure", "duplicate_time", "invalid", "used", "nonzero_flags"):
        print(k, sum(r[k] for r in stars.values()))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--compare", type=Path, help="directory with the exact 33 original IRSA downloads"
    )
    args = p.parse_args()
    if args.compare:
        data, report = extract(args.compare)
        require(data == lzma.decompress(FROZEN.read_bytes()), "different CSV")
        require(report == json.loads(MANIFEST.read_bytes()), "different selection")
    summary()
