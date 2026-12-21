"""One fixed-sample comparison of two scientific choices on the 33 known systems."""

import json

from docs.benchmarks.bls_objective import analysis, fold, graphic, study, verify
from docs.benchmarks.development275.schedule import require

LINK = "https://github.com/BowangLan/rastropy/tree/main/docs/benchmarks/"


def transitions(stars, keys):
    """Compare the first global trial and the entire mask. Count ties separately."""
    changes = []
    for row in stars:
        left, right = (row[k] for k in keys)
        require(left["ref"] == right["ref"], "reference choice")
        ref = row["ref"]
        require(left["labels"][ref]["period"] == right["labels"][ref]["period"], "period label")
        changes.append(
            dict(
                period=left["days"] != right["days"],
                mask=left["mask"] != right["mask"],
                cuts=left["post"] != right["post"],
                band=left["selected"] != right["selected"],
            )
        )
    primary = [r for r in stars if r["primary"]]
    require(len(primary) == 15, "in-range sample")
    count = analysis.transitions(*([r[k]["direct"] for r in primary] for k in keys))
    # The generic display also handles equal vs. inverse-variance weights.
    counts = {str(i): count.pop(k) for i, k in enumerate(analysis.SCORES)}
    return dict(count, **counts), changes


def panel(
    stars,
    timing,
    *,
    keys=analysis.SCORES,
    indices=(0, 1),
    names=analysis.LABELS,
    score="Depth SNR",
    title="Depth SNR with equal weights",
):
    count, changes = transitions(stars, keys)
    return dict(
        change=count,
        changes=changes,
        indices=indices,
        names=names,
        timing=timing,
        score=score,
        title=title,
    )


def bundle(curves, pairs, *, title, intro, detail, slug):
    require(len(curves) == 33 and len(pairs) > 0, "known curves")
    settings = [{k: v for k, v in pair.items() if k != "changes"} for pair in pairs]
    stars = []
    for idx, item in enumerate(curves):
        require(idx == item["index"], "target order")
        changes = [p["changes"][idx] for p in pairs]
        stars.append(dict(item, changes=changes))
    a, b = settings[0]["indices"]
    priority = [
        r["index"]
        for r in stars
        if r["primary"] and r["fits"][a]["direct"] != r["fits"][b]["direct"]
    ]
    fallback = [r["index"] for r in stars if r["primary"] and r["changes"][0]["mask"]]
    return dict(
        stars=stars,
        pairs=settings,
        title=title,
        intro=intro,
        detail=detail,
        url=LINK + slug,
        start=(priority or fallback or [0])[0],
    )


def view(data, file="explorer.html"):
    template = (study.HERE / file).read_text()
    slots = {
        "__PLOTS__": (study.HERE / "plot.html").read_text().rstrip(),
        "__STYLE__": (study.HERE / "base.css").read_text().rstrip(),
        "__DATA__": json.dumps(data, separators=(",", ":"), allow_nan=False).replace(
            "<", r"\u003c"
        ),
    }
    for key, content in slots.items():
        require(template.count(key) == 1, "one " + key + " slot")
        template = template.replace(key, content)
    return template


def interactive(stars, stats, curves):
    comparison = panel(stars, stats["timing"])
    c = comparison["change"]
    intro = (
        "Likelihood matched the published period for "
        f"{c['0']} of 15 systems. Depth signal-to-noise (SNR) matched {c['1']}. "
        "We refitted each period with both scores on the same observations. "
        "Astropy and Rastropy agreed for each score."
    )
    detail = (
        "Likelihood favors a large drop in the fitted box. Depth SNR also "
        "accounts for uncertainty in the brightness outside the box. "
        "The objectives can select different windows at the same trial period. "
        "This comparison gives every observation equal weight."
    )
    payload = bundle(
        curves,
        [comparison],
        title="Does the score change the winning eclipse period?",
        intro=intro,
        detail=detail,
        slug="bls_objective",
    )
    return view(payload)


def artifacts(records, counts):
    from docs.benchmarks.bls_objective import illustration, known_report

    stars = analysis.systems(records)
    stats = analysis.compare_known(stars)
    timing = stats["timing"]
    return {
        "known-visits.csv": analysis.visits_csv(records, []),
        "periods.csv": analysis.stars_csv(stars),
        "timing.svg": graphic.timing(timing),
        "timing-mobile.svg": graphic.timing(timing, mobile=True),
        "j1513.svg": illustration.chart(stars),
        "j1513-mobile.svg": illustration.chart(stars, mobile=True),
        "compare.html": interactive(stars, stats, fold.binaries(stars)),
        "KNOWN.md": known_report.render(stars, stats, counts),
    }


def publish(*, git=False, grids=False, refit=False, check=False):
    records, counts = verify.known_records(git=git, grids=grids, refit=refit)
    for name, text in artifacts(records, counts).items():
        path = study.HERE / name
        if check:
            require(path.read_bytes() == text.encode(), "rebuild " + name)
        else:
            path.write_bytes(text.encode())
    print(counts["known"])


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--git", action="store_true", help="verify the measured checkout")
    cli.add_argument("--grids", action="store_true", help="rebuild complete trial axes")
    cli.add_argument("--refit", action="store_true", help="ask Astropy to refit every maximum")
    cli.add_argument("--check", action="store_true", help="check the stored products")
    publish(**vars(cli.parse_args()))
