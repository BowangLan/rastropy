"""Verify the matching decisions, align exposure data and build a label-free FITS table."""

import argparse
import csv
import hashlib
import json
import lzma
import re
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.infrared_controls import catalog
from docs.benchmarks.infrared_survey import archive, convert, normalize
from examples import infrared_search as app

HERE = catalog.HERE
LITERATURE = archive.HERE
COLUMNS = (normalize.FIELDS + "\n").encode("ascii")
INPUT = "33e4d819076e8e3b25087f4ce5a4252d27f8e72837e312607c9e5d78eb0df145"


def rows(folder, name):
    with (folder / (name + ".csv")).open(encoding="ascii", newline="") as f:
        return list(csv.DictReader(f))


def eligible(data):
    fields = defaultdict(list)
    for r in data:
        require(r["member"] in ("host", "option"), "member")
        fields[int(r["parent"])].append(
            catalog.Source(
                r["name"],
                r["ps1"],
                float(r["ra"]),
                float(r["dec"]),
                *(int(r[k]) for k in catalog.Source._fields[4:]),
            )
        )
    return fields


def selection(folder=HERE):
    """Rerank all admissible candidates. Recovering the omitted rows needs the raw queries."""
    targets = catalog.hosts()
    cohorts = json.loads((folder / "queries.json").read_bytes())
    decisions = rows(folder, "selection")
    pool = rows(folder, "eligible")
    require(len(decisions) == 823 and len(cohorts) == len(list(catalog.batches(targets))), "sample")
    for meta, (name, group) in zip(cohorts, catalog.batches(targets), strict=True):
        require(meta["file"] == name and meta["centers"] == len(group), "field coverage")
        require(meta["request"] == hashlib.sha256(catalog.request(group)).hexdigest(), "request")
        require(re.fullmatch("[0-9a-f]{64}", meta["records"]), "input hash")
        ids = {s.parent for s in group}
        require(
            meta["rows"] == sum(int(d["field"]) for d in decisions if int(d["parent"]) in ids),
            "row count",
        )
    fields = eligible(pool)
    rebuilt, options, pairs = catalog.choose(targets, fields)
    require(catalog.csv_bytes(pairs) == (folder / "pairs.csv").read_bytes(), "matching order")
    require(catalog.csv_bytes(options) == (folder / "eligible.csv").read_bytes(), "options")
    for actual, old in zip(rebuilt, decisions, strict=True):
        require(actual.pop("field") <= int(old["field"]), "selection size")
        for k, v in actual.items():
            require(old[k] == str(v), f"selection mismatch {k}")
    require(len(pairs) == len({p["control"] for p in pairs}), "distinct comparison sources")
    return pairs


def targets(pairs):
    return [dict(ParentSamp=p["control"], RAJ2000=p["ra"], DEJ2000=p["dec"]) for p in pairs]


def batches(pairs):
    controls = targets(pairs)
    for table, n in (("all", 64), ("neo", 16)):
        for lo in range(0, len(controls), n):
            yield table, f"{table}{lo:03d}.tbl", controls[lo : lo + n]


def obtain(folder, cache, download=False):
    """Use the original Gator aperture, columns and quality fields. No catalog labels are sent."""
    pairs = selection(folder)
    cache.mkdir(exist_ok=True, parents=True)
    table = bytearray(COLUMNS)
    manifest = dict(
        pairs=sha(folder / "pairs.csv"),
        hosts=INPUT,
        fields=normalize.FIELDS,
        queries=[],
    )
    for kind, name, group in batches(pairs):
        path = cache / name
        if download and not path.exists():
            print("Requesting", name, len(group), flush=True)
            response = archive.fetch(kind, group)
            with path.open("xb") as f:
                f.write(response)
        raw = path.read_bytes()
        count = archive.count(raw, kind)
        records = normalize.exposures(raw, kind, group) if count else []
        require(len(records) == count, "exposure count")
        data = normalize.encode(records)
        manifest["queries"].append(
            dict(
                file=name,
                n=len(group),
                rows=count,
                matched=len({r[0] for r in records}),
                sha256=hashlib.sha256(data).hexdigest(),
            )
        )
        table.extend(data)
        print(name, count, flush=True)
    manifest["sha256"] = hashlib.sha256(table).hexdigest()
    return bytes(table), (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()


def controls(pairs, folder):
    raw = lzma.decompress((folder / "field.csv.xz").read_bytes())
    meta = json.loads((folder / "field.json").read_bytes())
    require(meta["sha256"] == hashlib.sha256(raw).hexdigest(), "field photometry")
    require(meta["pairs"] == sha(folder / "pairs.csv") and meta["hosts"] == INPUT, "pairing")
    require(meta["fields"] == normalize.FIELDS, "columns")
    lines = iter(raw.splitlines(keepends=True))
    require(next(lines) == COLUMNS, "field header")
    out = []
    for (_, name, group), m in zip(batches(pairs), meta["queries"], strict=True):
        require(m["file"] == name and m["n"] == len(group), "batch")
        values = [next(lines) for _ in range(m["rows"])]
        require(hashlib.sha256(b"".join(values)).hexdigest() == m["sha256"], "photometry batch")
        rows = np.fromiter(map(convert.rows, values), dtype=app.FIELDS, count=len(values))
        used = set(map(int, rows["parent"]))
        require(used <= {s["ParentSamp"] for s in group} and len(used) == m["matched"], "IDs")
        require(np.all((rows["dist"] >= 0) & (rows["dist"] <= 2)), "aperture")
        require(np.all((rows["mjd"] > 55000) & (rows["mjd"] < 61000)), "epoch")
        out.append(rows)
    require(next(lines, None) is None, "unaccounted exposures")
    return np.concatenate(out)


def source(folder=HERE):
    pairs = selection(folder)
    require(sha(LITERATURE / normalize.SAMPLE) == INPUT, "host exposure data")
    names, raw = convert.source(LITERATURE)
    ids = np.array([p["parent"] for p in pairs], dtype=np.int64)
    other = ids + catalog.OFFSET
    require(np.all(np.isin(ids, names)) and ids[-1] < other[0], "host order")
    measured = raw[np.isin(raw["parent"], ids)]
    reference = controls(pairs, folder)
    table = np.concatenate((measured, reference))
    parents = np.concatenate((ids, other))
    return parents, table


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--folder", type=Path, default=HERE)
    cli.add_argument("--cache", type=Path, help="reprocess raw Gator responses")
    cli.add_argument("--download", action="store_true", help="obtain missing batches")
    cli.add_argument("--save", action="store_true", help="write new normalized files")
    cli.add_argument("--fits", type=Path, help="write a new FITS input")
    args = cli.parse_args()
    if args.download or args.save:
        require(args.cache, "specify an archive cache")
    folder = args.folder
    if args.cache:
        raw, manifest = obtain(folder, args.cache, args.download)
        path, index = folder / "field.csv.xz", folder / "field.json"
        if args.save:
            require(not path.exists() and not index.exists(), "existing sample")
            with lzma.open(path, "xb", preset=6) as f:
                f.write(raw)
            with index.open("xb") as f:
                f.write(manifest)
        else:
            require(lzma.decompress(path.read_bytes()) == raw, "field rows")
            require(index.read_bytes() == manifest, "replay manifest")
    parents, table = source(folder)
    print(dict(Counter(r["status"] for r in rows(folder, "selection"))))
    print("Matched pairs", len(parents) // 2, "exposures", len(table))
    if args.fits:
        print("FITS", convert.build(args.fits, parents, table))


if __name__ == "__main__":
    main()
