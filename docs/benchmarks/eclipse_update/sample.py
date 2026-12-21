"""Generate search seeds and a separate, chronologically last evaluation sample."""

import argparse
import csv
import io
import json
import lzma
from pathlib import Path

from docs.benchmarks.bls_resolution import later
from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.eclipse_grid.study import digest
from docs.benchmarks.keller_sample import archive
from docs.benchmarks.keller_sample.verify import read

HERE = Path(__file__).resolve().parent
SEEDS = HERE / "seeds.csv"
DATA = HERE / "evaluation.csv.xz"
SUMMARY = HERE / "selection.json"
SELECTED = "f5529c94401fbf6077071c2fdfebc23cc30ba75c01b5bf81a02a6a3933dc0f56"


def held_out(r):
    return (
        60310 <= float(r["mjd"]) < 61041
        and int(r["programid"]) in (1, 2, 3)
        and r["filtercode"] in ("zg", "zr", "zi")
        and 0 <= int(r["catflags"]) < 32768
    )


def disjoint(*series):
    ids = [int(r["expid"]) for rows in series for r in rows]
    times = [float(r["hjd"]) for rows in series for r in rows]
    require(len(set(ids)) == len(ids), "reused detection")
    require(
        all(a < b for a, b in zip(times, times[1:], strict=False)), "overlapping observation dates"
    )


def extract(folder):
    prior, summary = later.extract(folder)
    require(lzma.decompress(later.FROZEN.read_bytes()) == prior, "changed update file")
    require(json.loads(later.MANIFEST.read_bytes()) == summary, "changed update metadata")
    early, updates, _ = later.observations()
    inputs = json.loads((archive.HERE / "provenance.json").read_bytes())
    out = io.StringIO()
    report = {}
    w = csv.DictWriter(out, fieldnames=archive.FIELDS, lineterminator="\n")
    w.writeheader()
    for source in archive.catalog():
        name = source["name"]
        raw = (folder / (name + ".csv")).read_bytes()
        require(digest(raw) == inputs[name]["sha256"], "different archive")
        data = csv.DictReader(io.StringIO(raw.decode("ascii")))
        used, report[name] = later.selected(data, window=held_out)
        disjoint(early[name], updates[name], used)
        for r in used:
            w.writerow(dict(name=name, **{k: r[k] for k in archive.FIELDS[1:]}))
    payload = out.getvalue().encode("ascii")
    return payload, dict(
        discovery=later.EARLY,
        update=summary["extracted"],
        evaluation=digest(payload),
        responses=later.INPUT,
        stars=report,
    )


def seeds():
    """Limit the file used by the fitting script to the original search winner."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(("name", "band", "index"))
    for i, info in enumerate(archive.catalog()):
        name = info["name"]
        original = read(i)["science"]
        require(name == original["name"], "seed name")
        band = original["decision"]["selected"]
        writer.writerow((name, band, original["bands"][band]["winner"]))
    return buf.getvalue().encode("ascii")


def observations():
    early, updates, info = later.observations()
    require(sha(SUMMARY) == SELECTED, "selection")
    meta = json.loads(SUMMARY.read_bytes())
    require(
        meta["responses"] == later.INPUT and meta["discovery"] == later.EARLY, "earlier samples"
    )
    require(meta["update"] == digest(lzma.decompress(later.FROZEN.read_bytes())), "update data")
    raw = lzma.decompress(DATA.read_bytes())
    require(digest(raw) == meta["evaluation"], "evaluation data")
    new = later.groups(raw)
    require(list(new) == list(early) == list(meta["stars"]), "evaluation inventory")
    for name, rows in new.items():
        disjoint(early[name], updates[name], rows)
        require(info[name]["status"] == "eligible", "update record")
        ordered, counts = later.selected(rows, window=held_out)
        require(ordered == rows and counts == meta["stars"][name], "counts and selection")
    return early, updates, new


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--compare", type=Path, help="folder with the exact 33 original responses")
    args = p.parse_args()
    if args.compare:
        payload, summary = extract(args.compare)
        require(payload == lzma.decompress(DATA.read_bytes()), "changed evaluation extract")
        require(summary == json.loads(SUMMARY.read_bytes()), "changed summary")
    require(SEEDS.read_bytes() == seeds(), "discovery peaks")
    for group in observations():
        n = list(map(len, group.values()))
        print(len(group), sum(n), min(n), max(n))
