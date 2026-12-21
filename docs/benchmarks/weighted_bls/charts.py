"""Two independently timed calls and two matched weight comparisons on the same stars."""

import argparse

from docs.benchmarks.bls_objective import binaries, graphic
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.weighted_bls import analysis as a
from docs.benchmarks.weighted_bls import crossover, report, study
from docs.benchmarks.weighted_bls.graphic import matrix


def interactive(stars, stats):
    pairs = []
    for i, k in enumerate(a.SCORES):
        panel = binaries.panel(
            stars,
            stats[k]["timing"],
            keys=a.pair(k),
            indices=(i, i + 2),
            names=a.NAMES,
            score=a.LABELS[k],
            title=a.LABELS[k] + " with reported errors",
        )
        require(panel["change"] == stats[k]["change"], "displayed changes")
        pairs.append(panel)
    payload = binaries.bundle(
        a.curves(stars),
        pairs,
        title="Do reported errors change the fitted eclipse?",
        intro=(
            "We searched every period twice, first giving each measurement equal weight "
            "and then using its reported uncertainty. Switch scores to compare the same "
            "observations under each definition of a dip."
        ),
        detail=(
            "Reported errors give each observation a weight of one over its squared "
            "magnitude error. Both fits use exactly the same brightness measurements, "
            "frequency grid and allowed durations. The geometric mask and the phase "
            "bins used by the scorer can differ near a boundary."
        ),
        slug="weighted_bls",
    )
    return binaries.view(payload)


def artifacts(stars, meta, records):
    stats = a.compare(stars)
    boxes = a.windows(stars)
    files = {
        "compare.html": interactive(stars, stats),
        "periods.csv": a.periods(stars),
        "visits.csv": a.visits(records),
        "boxes.csv": a.base.table(boxes),
        "crossover.csv": a.base.table(crossover.rows(stars)),
        "recovery.svg": matrix(stars, False),
        "recovery-mobile.svg": matrix(stars, True),
    }
    for score in a.SCORES:
        timing = stats[score]["timing"]
        for mobile in (False, True):
            name = score + ("-mobile" if mobile else "") + ".svg"
            files[name] = graphic.timing(
                timing, mobile=mobile, score=a.LABELS[score], weighted=True
            )
        files[score.upper() + ".md"] = report.report(stars, stats, meta, boxes, score)
    return files


def publish(*, git=False, grids=False, refit=False, check=False):
    stars, meta, records = a.load(git=git, grids=grids, refit=refit)
    for name, content in artifacts(stars, meta, records).items():
        path = study.HERE / name
        if check:
            require(path.read_bytes() == content.encode(), "rebuild " + name)
        else:
            path.write_bytes(content.encode())
    stats = a.compare(stars)
    for key, panel in stats.items():
        print(key, meta["weighted"][key])
        print(panel["change"])
        print(panel["timing"]["cpu"]["sum"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--git", action="store_true", help="verify the measured code")
    cli.add_argument("--grids", action="store_true", help="reconstruct all trials")
    cli.add_argument("--refit", action="store_true", help="refit every maximum and no-fit slot")
    cli.add_argument("--check", action="store_true", help="compare all recorded artifacts")
    publish(**vars(cli.parse_args()))
