"""Rebuild the paired prediction charts after checking both full discovery studies."""

import argparse
import json

from docs.benchmarks.bls_objective import binaries, fold
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import digest
from docs.benchmarks.score_forecast import analysis as a
from docs.benchmarks.score_forecast import equal, overview, report
from docs.benchmarks.weighted_bls import analysis as sources


def scene(row, t, mag, *, later):
    """Only the discovery fit can choose the period. Repack at the indicated dates."""
    fits = []
    for key in a.KEYS:
        f = row["fits"][key]
        p = f["phase"]
        compact = {
            k: f[k]
            for k in (
                "days",
                "duration",
                "center",
                "maxima",
                "direct",
                "steps",
                "closest_steps",
                "rejected",
            )
        }
        fits.append(
            dict(
                **compact,
                hit=f["direct"],
                in_transit=p["inside"] if later else f["in_transit"],
                mask=p["mask"] if later else f["mask"],
            )
        )
    return dict(n=len(t), fits=fits, curve=fold.pack((t, -mag, None), fits))


def display(row, groups):
    name = row["name"]
    t0, mag0, t, mag = a.dates(*(group[name] for group in groups))
    require((digest(t), digest(mag)) == (row["time"], row["magnitude"]), "later observations")
    metrics = []
    for k in a.KEYS:
        f = row["fits"][k]
        p = f["phase"]
        require(p["eligible"], "contrast coverage")
        metrics.append(
            dict(
                inside=p["inside"],
                approved=f["post"],
                contrast=p["contrast"],
                supported=p["supported"],
                tail=p["tail"],
                limit=f["limit"]["floor"],
                possible=f["limit"]["possible"],
                fainter=p["fainter"],
                pairs=p["pairs"],
            )
        )
    return dict(
        name=name,
        period=row["period"],
        pre=row["pre"],
        primary=row["primary"],
        metrics=metrics,
        discovery=scene(row, t0, mag0, later=False),
        later=scene(row, t, mag, later=True),
        changes=[a.difference(row, i, j)["delta"] for i, j in a.PAIRS],
    )


def data(rows, summary, groups):
    stars = [display(row, groups) for row in rows]
    names = [r["name"] for r in stars]
    require(names == list(groups[0]) and len(stars) == 33, "source order")
    settings = []
    for j, (i, k) in enumerate(a.PAIRS):
        pair = summary["changes"][j]
        require((pair["first"], pair["second"]) == (a.KEYS[i], a.KEYS[k]), "paired settings")
        settings.append(
            dict(
                indices=[i, k],
                title=(
                    "Score with equal weights",
                    "Score with reported errors",
                    "Weights for likelihood",
                    "Weights for depth SNR",
                )[j],
                names=overview.SCORES if j < 2 else overview.WEIGHTS,
                higher=pair["higher"],
                lower=pair["lower"],
                same=pair["same"],
                means=[summary["methods"][a.KEYS[lane]]["contrast"] for lane in (i, k)],
                delta=pair["delta"],
            )
        )
    return dict(
        stars=stars,
        settings=settings,
        divisor=a.DIVISOR,
        start=names.index("J1513+7037"),
    )


def artifacts(rows, groups):
    for name, raw in equal.files(rows).items():
        require((a.HERE / name).read_bytes() == raw, "preserve original " + name)
    summary = a.summary(rows)
    summary["overlap"] = report.overlap(rows)
    view = binaries.view(data(rows, summary, groups), file=a.HERE / "explorer.html")
    return {
        "summary.json": (
            json.dumps(summary, indent=2, allow_nan=False, sort_keys=True) + "\n"
        ).encode(),
        "full.csv": a.predictions(rows),
        "changes.csv": a.changes(rows),
        "overview.svg": overview.chart(summary).encode(),
        "overview-mobile.svg": overview.chart(summary, mobile=True).encode(),
        "REPORT.md": report.report(rows, summary),
        "compare.html": view.encode(),
    }


def load(*, git=False, refit=False):
    require(sources.KEYS == a.KEYS, "matching settings")
    stars, meta, _ = sources.load(git=git, grids=refit, refit=refit)
    require(all(meta["weighted"][k]["trials"] == 428950215 for k in sources.SCORES), "full grids")
    groups = a.sample.observations()
    return a.evaluate(stars, groups), groups


def publish(*, git=False, refit=False, check=False):
    rows, groups = load(git=git, refit=refit)
    files = artifacts(rows, groups)
    for name, raw in files.items():
        path = a.HERE / name
        if check:
            require(path.read_bytes() == raw, "rebuild " + name)
        else:
            path.write_bytes(raw)
        print(name, digest(raw))
    print(json.loads(files["summary.json"])["overlap"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true", help="check each published file")
    cli.add_argument("--git", action="store_true", help="check measured revisions")
    cli.add_argument("--refit", action="store_true", help="rebuild trial axes and replay maxima")
    publish(**vars(cli.parse_args()))
