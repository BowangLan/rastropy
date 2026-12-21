"""Build each downloadable selection file from all nine checked wheels for that edition."""

import argparse
import json
from pathlib import Path
from urllib.request import urlopen

from docs.benchmarks.demo_local import catalog as c
from docs.benchmarks.development275.schedule import ROOT, require, sha
from docs.benchmarks.doctor_check import catalog as base
from docs.benchmarks.doctor_check.prepare import write
from docs.benchmarks.eclipse_grid.study import digest

TAGS = {7: "preview-20261221-730d964", 8: "timeseries8-20261221-730d964"}
RUN = c.BALANCED


def build_matrix():
    """Include every hosted installation. Derive the URIs, never follow recorded links."""
    out = {v: {} for v in TAGS}
    for key, (row, report) in c.read(RUN).items():
        v = row["edition"]
        url = base.address(v, row["name"], row["sha"], tags=TAGS)
        doc = json.loads((RUN.folder / key / "routes.json").read_bytes())
        out[v][key] = (dict(row, url=url), doc, report)
    return out


def assets(edition, matrix):
    rows = [r for r, _, _ in matrix[edition].values()]
    require(
        [(r["python"], r["host"]) for r in rows]
        == [(p, h) for p in base.PYTHONS for h in base.HOSTS],
        "nine wheels per release",
    )
    for r in rows:
        require(r["edition"] == edition and r["revision"] == RUN.revision, "source edition")
        name = base.name(edition, r["host"], r["python"])
        require(r["name"] == name, "release filename")
        require(r["url"] == base.address(edition, name, r["sha"], tags=TAGS), "pinned URL")
    return base.assets(edition, rows, tags=TAGS, revision=RUN.revision, runs=RUN.ids)


def read():
    matrix = build_matrix()
    for v, tag in TAGS.items():
        for name, raw in assets(v, matrix).items():
            write(ROOT / "docs/releases" / tag / name, raw, check=True)
    return matrix


def prepare(data, full, series, *, check=False):
    """Re-verify all original ZIPs and both source distributions before extracting any wheel."""
    sources = {7: full, 8: series}
    c.prepare(RUN, data, sources, check=True)
    matrix = build_matrix()
    for v, tag in TAGS.items():
        files = assets(v, matrix)
        for name, raw in files.items():
            write(ROOT / "docs/releases" / tag / name, raw, check=check)
        for key, (row, _, _) in matrix[v].items():
            entry, binary, _ = c.archive(RUN, data, sources[v], v, row["host"], row["python"])
            require(entry == {k: value for k, value in row.items() if k != "url"}, key)
            files[row["name"]] = binary
        for name, raw in files.items():
            write(data / tag / name, raw, check=check)
        folder = data / tag
        require(sorted(p.name for p in folder.iterdir()) == sorted(files), "upload contents")
        print(tag, len(files), sha(folder / "SHA256SUMS"))
    return read()


def public(path):
    """Independently download the manifests and each binary, including foreign platforms."""
    for v, entries in read().items():
        tag = TAGS[v]
        base_url = f"{base.REPO}/releases/download/{tag}/"
        metadata = {name: digest(data) for name, data in assets(v, {v: entries}).items()}
        targets = [(k, base_url + k, s) for k, s in metadata.items()]
        targets.extend(
            (r["name"], r["url"].split("#")[0], r["sha"]) for r, _, _ in entries.values()
        )
        for leaf, url, checksum in targets:
            dest = path / tag / leaf
            if not dest.exists():
                with urlopen(url, timeout=120) as response:
                    raw = response.read()
                require(digest(raw) == checksum, "public payload " + leaf)
                write(dest, raw)
            require(sha(dest) == checksum, "downloaded file " + leaf)
            print(checksum, tag, leaf, flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    build = sub.add_parser("prepare")
    for arg in ("data", "full", "series"):
        build.add_argument(arg, type=Path)
    build.add_argument("--check", action="store_true")
    sub.add_parser("public").add_argument("path", type=Path)
    sub.add_parser("check")
    args = cli.parse_args()
    if args.command == "prepare":
        prepare(args.data, args.full, args.series, check=args.check)
    elif args.command == "public":
        public(args.path)
    else:
        read()
