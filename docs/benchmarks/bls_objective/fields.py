"""Pair the two rankings on the same field data. Time depth SNR against itself."""

import argparse

from docs.benchmarks.bls_objective import analysis as a
from docs.benchmarks.bls_objective import binaries, fold, graphic, study, verify
from docs.benchmarks.development275.schedule import require


def outcomes(stats, names):
    """Use neutral left and right IDs in the offline view. Verify all denominators."""
    panels = {}
    for case in a.signals.CASES:
        panels[case] = {}
        for group in ("all", "screen"):
            item = stats[case][group]
            values = panels[case][group] = {"considered": item["considered"]}
            for key in ("counts", "supported"):
                change = item[key].copy()
                totals = [change.pop(k) for k in names]
                require(change["n"] == 64, "denominator")
                require(
                    totals == [change["retained"] + change[k] for k in ("lost", "gained")],
                    "paired counts",
                )
                require(change["missed"] == 64 - sum(totals) + change["retained"], "joint misses")
                values[key] = dict(change, totals=totals)
    return panels


def policy(curves, stats, *, keys=a.SCORES, names=a.LABELS, label="Depth SNR and likelihood"):
    """Cross-check every plotted decision before embedding any display data."""
    result = outcomes(stats, keys)
    order = a.signals.sources()
    for case, rows in curves.items():
        require([r["source"] for r in rows] == list(order), "Gaia identities")
        for group in ("all", "screen"):
            item = result[case][group]
            eligible = [r["eligible"] and (group == "all" or r["passes"]) for r in rows]
            require(sum(eligible) == item["considered"], "selected sample")
            for column, flag in (("counts", "hit"), ("supported", "confirmed")):
                counts = item[column]
                answers = [
                    tuple(ok and r["fits"][i][flag] for i in (0, 1))
                    for ok, r in zip(eligible, rows, strict=True)
                ]
                for key, pair in (
                    ("retained", (True, True)),
                    ("missed", (False, False)),
                    ("gained", (False, True)),
                    ("lost", (True, False)),
                ):
                    require(answers.count(pair) == counts[key], "paired map " + key)
    require(set(curves) == set(result), "scenario membership")
    return dict(rows=curves, stats=result, names=names, label=label)


def view(policies, *, title, intro, slug, times=None):
    rows = policies[0]["rows"]["depth4"]
    changed = [r["index"] for r in rows if r["fits"][0]["hit"] != r["fits"][1]["hit"]]
    start = changed[0] if changed else 0
    data = dict(
        policies=policies,
        title=title,
        intro=intro,
        url=binaries.LINK + slug,
        start=start,
        times=times,
    )
    return binaries.view(data, file="field.html")


def survey(curves, stats, times):
    return view(
        [policy(curves, stats)],
        title="Which eclipse peaks survive a change of score?",
        intro="Compare likelihood with depth signal-to-noise (SNR). Both use the same "
        "observations, equal weights and trial periods. An injected eclipse tests recovery. "
        "An alert in a control adds work for the observer.",
        slug="bls_objective/FIELD.md",
        times=times,
    )


def artifacts(records, original, counts):
    from docs.benchmarks.bls_objective import field_report

    rows = a.population(records, original)
    stats = a.classify(rows)
    costs = a.costs(records)
    curves = fold.fields(rows)
    return {
        "survey.html": survey(curves, stats, costs),
        "recovery.svg": graphic.recovery({"field": stats}),
        "recovery-mobile.svg": graphic.recovery({"field": stats}, mobile=True),
        "field-outcomes.csv": a.field_csv(rows),
        "field-visits.csv": a.visits_csv([], records),
        "field-pairs.csv": field_report.pairs(stats),
        "FIELD.md": field_report.report(rows, stats, costs, counts),
    }


def publish(*, git=False, grids=False, refit=False, check=False):
    _, gaia, original, counts = verify.all_records(git=git, grids=grids, refit=refit)
    for file, text in artifacts(gaia, original, counts["gaia"]).items():
        path = study.HERE / file
        if check:
            require(path.read_bytes() == text.encode(), f"regenerate {file}")
        else:
            path.write_bytes(text.encode())


if __name__ == "__main__":
    arguments = argparse.ArgumentParser(description=__doc__)
    for option in ("git", "grids", "refit", "check"):
        arguments.add_argument("--" + option, action="store_true")
    publish(**vars(arguments.parse_args()))
    print("384 paired cases with two ranking objectives")
