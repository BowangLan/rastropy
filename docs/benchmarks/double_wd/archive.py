"""Collect the two IRSA cones and audit their timestamps before any period search."""

import argparse
import csv
import io
import json
import lzma
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from astropy import units as u
from astropy.coordinates import EarthLocation, SkyCoord, solar_system_ephemeris
from astropy.time import Time
from astropy.utils import data, iers

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development309.run import digest
from docs.benchmarks.keller_sample.archive import URL

HERE = Path(__file__).resolve().parent
SAMPLE = HERE / "observations.csv.xz"
INDEX = HERE / "provenance.json"
TARGETS = HERE / "targets.csv"
CATALOG = "b637b89aec5a3f10d3354e54b0eb3af211cf55a897f4b0c5c42a53fef0d93410"
MANIFEST = "5fcb10ea09c2d22e2fecad0ddd21ba492f3a0d2681250c90e438b24c5c553aa5"
CONES = {"raw": "0.000277778", "wide": "0.000555556"}
EPOCH = 2450000
FIELDS = (
    "oid",
    "expid",
    "mjd",
    "exptime",
    "hjd",
    "filtercode",
    "mag",
    "magerr",
    "programid",
    "catflags",
    "ra",
    "dec",
)
SITE = EarthLocation.from_geodetic(243.137 * u.deg, 33.356 * u.deg, 1706 * u.m)


def targets():
    require(sha(TARGETS) == CATALOG, "published positions and ephemerides")
    return list(csv.DictReader(TARGETS.read_text().splitlines()))


def sky(row):
    return SkyCoord(row["ra_hms"], row["dec_dms"], unit=(u.hourangle, u.deg), frame="icrs")


def url(row, cone):
    pos = sky(row)
    ra, dec = pos.ra.deg, pos.dec.deg
    return f"{URL}?POS=CIRCLE+{ra:.9f}+{dec:.9f}+{CONES[cone]}&FORMAT=CSV&BAD_CATFLAGS_MASK=32768"


def fetch(folder):
    for cone in CONES:
        destination = folder / cone
        destination.mkdir(parents=True, exist_ok=True)
        for target in targets():
            name = target["name"]
            path = destination / f"{name}.csv"
            if not path.exists():
                raw = subprocess.check_output(
                    [
                        "curl",
                        "--proto",
                        "=https",
                        "-fsSL",
                        "--max-time",
                        "200",
                        "--retry",
                        "2",
                        "--max-filesize",
                        "6000000",
                        url(target, cone),
                    ]
                )
                require(raw.startswith(b"oid,expid,hjd,mjd,mag,magerr,"), "IRSA response")
                with path.open("xb") as output:
                    output.write(raw)
            print(name, cone, sha(path), flush=True)


def align(start_mjd, seconds, position):
    """UTC exposure start, time of midpoint, then light travel to each reference frame."""
    with (
        data.conf.set_temp("allow_internet", False),
        iers.conf.set_temp("auto_download", False),
        solar_system_ephemeris.set("builtin"),
    ):
        start = Time(start_mjd, format="mjd", scale="utc", location=SITE)
        middle = start + seconds * (0.5 * u.s)
        helio = middle.light_travel_time(position, kind="heliocentric")
        bary = middle.tdb + middle.light_travel_time(position, kind="barycentric")
        # Subtract the integer origin before collapsing two parts of a Julian date.
        hjd = (middle.utc.jd1 - EPOCH) + (middle.utc.jd2 + helio.jd)
        bjd = (bary.jd1 - EPOCH) + bary.jd2
    return hjd, bjd


def instrument(rows, position):
    groups = defaultdict(list)
    for item in rows:
        groups[item["oid"]].append((float(item["ra"]), float(item["dec"])))
    direction = np.array([np.median(v, axis=0) for v in groups.values()])
    objects = SkyCoord(direction[:, 0], direction[:, 1], unit="deg")
    span = float(objects[:, None].separation(objects[None, :]).arcsec.max())
    distance = float(objects.separation(position).arcsec.max())
    require(span < 0.25 and distance < 2.0, "object positions")
    return {
        "object_ids": sorted(groups),
        "max_pair_arcsec": round(span, 5),
        "max_centre_arcsec": round(distance, 5),
    }


def measure(rows, target):
    """Treat exposure identifiers as discrete. Never choose between conflicting rows."""
    n = len(rows)
    require(n >= 10 and len({int(r["expid"]) for r in rows}) == n, "independent exposures")
    require(all(r["name"] == target["name"] for r in rows), "star assignment")
    require(
        all(
            0 <= int(r["catflags"]) < 32768
            and int(r["programid"]) in (1, 2, 3)
            and r["filtercode"] in ("zg", "zr", "zi")
            for r in rows
        ),
        "ZTF selection",
    )
    values = np.array(
        [[float(r[k]) for k in ("mjd", "hjd", "exptime", "mag", "magerr")] for r in rows]
    )
    require(np.isfinite(values).all(), "finite photometry")
    m, h, exposure, _, errors = values.T
    require(58194 <= m[0] < m[-1] < 61041 and np.all(np.diff(m) > 0), "chronological dates")
    require(np.all(exposure > 0) and np.all(errors > 0), "metadata")
    position = sky(target)
    hjd, bjd = align(m, exposure, position)
    require(np.isfinite(bjd).all() and np.all(np.diff(bjd) > 0), "barycentric time order")
    residual = (h - EPOCH - hjd) * 86400
    require(np.max(np.abs(residual)) < 0.05, "heliocentric midpoint")
    info = dict(
        **instrument(rows, position),
        filters=dict(Counter(r["filtercode"] for r in rows)),
        exposures=dict(Counter(r["exptime"] for r in rows)),
        warnings=sum(int(r["catflags"]) != 0 for r in rows),
        early=int(np.count_nonzero(m < 58849)),
        full=int(np.count_nonzero(m < 60310)),
        later=int(np.count_nonzero(m >= 60310)),
        max_hjd_residual_seconds=round(float(np.max(np.abs(residual))), 6),
        delta_bjd_hjd_seconds=[
            round(float(v), 5) for v in np.percentile((bjd - (h - EPOCH)) * 86400, [0, 100])
        ],
    )
    return bjd, info


def prepare(folder):
    stream = io.StringIO()
    out = csv.DictWriter(
        stream, fieldnames=("name", *FIELDS, "bjd_tdb_minus_2450000"), lineterminator="\n"
    )
    out.writeheader()
    records = {}
    for target in targets():
        name = target["name"]
        files = {}
        sets = {}
        for cone in CONES:
            path = folder / cone / f"{name}.csv"
            rows = list(csv.DictReader(path.read_text(encoding="ascii").splitlines()))
            require(
                rows and len(rows) == len({x["expid"] for x in rows}), "one record per exposure"
            )
            files[cone] = dict(url=url(target, cone), sha256=sha(path), rows=len(rows))
            sets[cone] = {x["expid"]: x for x in rows}
        require(
            all(sets["wide"].get(k) == v for k, v in sets["raw"].items()),
            "unchanged shared exposures",
        )
        selected = sorted(sets["wide"].values(), key=lambda r: float(r["mjd"]))
        rows = [dict(name=name, **{k: r[k] for k in FIELDS}) for r in selected]
        corrected, info = measure(rows, target)
        for t, r in zip(corrected, rows, strict=True):
            out.writerow(dict(r, bjd_tdb_minus_2450000=repr(float(t))))
        records[name] = dict(files=files, **info)
        print(name, info["early"], info["full"], info["later"], flush=True)
    raw = stream.getvalue().encode("ascii")
    return raw, dict(targets_sha256=CATALOG, plain_sha256=digest(raw), stars=records)


def audit(*, times=True):
    require(sha(INDEX) == MANIFEST, "provenance seal")
    manifest = json.loads(INDEX.read_text())
    require(
        manifest["targets_sha256"] == CATALOG and manifest["archive_sha256"] == sha(SAMPLE),
        "published archive",
    )
    raw = lzma.decompress(SAMPLE.read_bytes())
    require(digest(raw) == manifest["plain_sha256"], "observations digest")
    groups = defaultdict(list)
    for row in csv.DictReader(raw.decode("ascii").splitlines()):
        groups[row["name"]].append(row)
    require(list(groups) == [r["name"] for r in targets()], "all seven systems")
    for target in targets():
        name = target["name"]
        rows = groups[name]
        record = manifest["stars"][name]
        for cone, info in record["files"].items():
            require(info["url"] == url(target, cone), "query position")
        require(
            len(rows) == record["files"]["wide"]["rows"] == record["full"] + record["later"],
            "sample counts",
        )
        if times:
            dates, info = measure(rows, target)
            t = np.array([float(x["bjd_tdb_minus_2450000"]) for x in rows])
            require(np.max(np.abs(t - dates)) * 86400 < 0.001, "barycentric replay within 1 ms")
            for k, v in info.items():
                if k not in ("max_hjd_residual_seconds", "delta_bjd_hjd_seconds"):
                    require(record[k] == v, k)
    return groups


def save(folder):
    raw, index = prepare(folder)
    payload = lzma.compress(raw)
    index["archive_sha256"] = digest(payload)
    require(not INDEX.exists() and not SAMPLE.exists(), "fresh destination")
    with SAMPLE.open("xb") as f:
        f.write(payload)
    with INDEX.open("x") as f:
        json.dump(index, f, indent=2, sort_keys=True)
        f.write("\n")


def compare(folder):
    """Do not overwrite the snapshot if IRSA now returns a different reduction."""
    captured = json.loads(INDEX.read_text())
    samples = audit()
    raw, info = prepare(folder)
    for name in samples:
        require(
            info["stars"][name]["files"] == captured["stars"][name]["files"],
            f"release changed for {name}",
        )
    rebuilt = csv.DictReader(raw.decode("ascii").splitlines())
    for group in samples.values():
        for r in group:
            current = next(rebuilt)
            for k in ("name", *FIELDS):
                require(r[k] == current[k], "archive field " + k)
    require(next(rebuilt, None) is None, "no extra observations")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--fetch", type=Path)
    mode.add_argument("--prepare", type=Path)
    mode.add_argument("--compare", type=Path)
    args = cli.parse_args()
    if args.fetch is not None:
        fetch(args.fetch)
    elif args.prepare is not None:
        save(args.prepare)
    elif args.compare is not None:
        compare(args.compare)
    else:
        print("Verified exposures", sum(map(len, audit().values())))
