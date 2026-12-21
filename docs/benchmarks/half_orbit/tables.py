"""Rebuild the paired binary comparison from the five sealed validation jobs."""

import argparse
import json

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.half_orbit import known as k
from docs.benchmarks.half_orbit import panels as p
from docs.benchmarks.half_orbit import study as s
from docs.benchmarks.half_orbit import verify


def changes(rows):
    """One row per star and setting. Keep pre-screen failures in the denominator."""
    data = []
    for r in rows:
        item = {key: v for key, v in r.items() if key not in p.TAGS}
        for tag in p.TAGS:
            item.update({f"{tag}_{key}": flag for key, flag in r[tag].items()})
        data.append(item)
    return k.forecast.csv_bytes(data)


def transitions(counts):
    data = []
    for setting in p.SETTINGS:
        for cohort, metrics in counts[setting].items():
            for name, measurement in metrics.items():
                if name != "changes":
                    data.append(dict(setting=setting, cohort=cohort, metric=name, **measurement))
    return k.forecast.csv_bytes(data)


def reported(counts, stats):
    lines = [
        "# How many additional candidates match a known period?",
        "",
        "Every comparison keeps the implementation, weights and objective fixed. "
        "The left count rejects a wide winner after fitting. The right count "
        "limits the fitted width during fitting, then tests the winning period and "
        "the number of observations as before. A gain or loss always refers to "
        "the named outcome. Gaining a veto means rejecting an additional source.",
        "",
        "[Summary](README.md) · [Individual outcomes](changes.csv) · "
        "[All transitions](transitions.csv) · [Original forecasts](../score_forecast/full.csv) · "
        "[Limited forecasts](limited.csv)",
        "",
        "## Validation work",
        "",
        "The first three columns of counts cover every period once per setting. "
        "Every period starting with the full duration list has the original "
        "solution available. Only groups where a duration disappears need another "
        "direct comparison. The last two counts describe a second, independently "
        "checked way to recover the first maximum.",
        "",
        "| Setting | All periods | Full list retained | Shorter list | "
        "Old box too wide | Competitive refits |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for key in p.SETTINGS:
        st = stats[key]
        lines.append(
            f"| {p.TITLES[key]} | {st['periods']:,} | {st['reused']:,} | "
            f"{st['full_periods']:,} | {st['removed']:,} | {st['refit']:,} |"
        )
    lines.extend(
        [
            "",
            f"All {sum(st['complete'] for st in stats.values()):,} bands "
            "gave the same winning indices and equal maxima in both calculations. "
            "A period only needs a competitive refit if its original winner was "
            "too wide and the original power can still meet or beat the best "
            "surviving power. [Assumptions and tie handling](PROOF.md) · "
            "[All counts by setting](work.json)",
            "",
            "## 15 in-range binaries from Table 1",
            "",
            "Each row counts systems. A direct match uses the first winning "
            "period within one frequency step of the reference. The equal-maximum "
            "row checks **any** tied peak, including the first. The earlier "
            "variability screen applies only to the row labeled all cuts. "
            "The primary result uses weighted likelihood and the post-search cuts.",
        ]
    )
    captions = {
        "direct": "Direct before cuts",
        "accepted_direct": "**Direct after post-search cuts**",
        "after_screen": "Direct after all cuts",
        "accepted": "Candidates for review",
        "tied": "Several equal maxima",
        "any_equal": "Any direct among equal maxima",
        "harmonic": "Harmonic before cuts",
        "accepted_harmonic": "Harmonic after post-search cuts",
        "duration": "Too wide",
        "veto": "Period veto",
        "membership": "Too few observations",
    }
    for key in p.SETTINGS:
        counts_one = counts[key]["primary"]
        lines.extend(
            [
                "",
                f"### {p.TITLES[key]}",
                "",
                "| Outcome | After fit | During fit | Kept | Gained | Lost | Neither |",
                "|---|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for name, title in captions.items():
            r = counts_one[name]
            lines.append(
                f"| {title} | {r['before']} | {r['during']} | {r['retained']} | "
                f"{r['gained']} | {r['lost']} | {r['missed']} |"
            )
    lines.extend(
        [
            "",
            "## All 33 systems",
            "",
            "Several vetoes can apply to one source. Forecast counts use all "
            "systems regardless of the cuts. Possible means that the later "
            "observing dates could permit the fixed test to pass with ideal "
            "data. The threshold is 1/2,640 for each prediction.",
            "",
            "| Setting | Changed periods | Changed discovery masks | Review | "
            "Possible | Later test passed |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for key in p.SETTINGS:
        items = counts[key]["all"]
        differences = items["changes"]
        cells = [
            f"{items[name]['before']} → {items[name]['during']}"
            for name in ("accepted", "testable", "supported")
        ]
        lines.append(
            f"| {p.TITLES[key]} | {differences.get('period_changed', 0)} | "
            f"{differences.get('mask_changed', 0)} | {' | '.join(cells)} |"
        )
    lines.extend(
        [
            "",
            "The [paired counts](transitions.csv) also separate every published table. "
            "Cohorts overlap. The 132 predictions per policy share data and some "
            "windows are identical. The later measurements were already used to "
            "evaluate the earlier predictions when this experiment was designed.",
            "",
        ]
    )
    return "\n".join(lines).encode()


def assemble(chosen, refs, stats):
    old = k.catalog(refs)
    new = k.catalog(refs, chosen)
    original = k.later(old, prior=True)
    restricted = k.later(new)
    require(sum(d["update"] + d["final"] for d in restricted) == 45673, "later measurements")
    rows = k.compare(old, new, original, restricted)
    require(len(rows) == 132, "33 stars and four settings")
    counts = k.metrics(rows)
    files = {
        "changes.csv": changes(rows),
        "transitions.csv": transitions(counts),
        "limited.csv": k.forecast.predictions(restricted),
        "work.json": (json.dumps(stats, sort_keys=True, indent=2, allow_nan=False) + "\n").encode(),
        "REPORT.md": reported(counts, stats),
        "comparison.svg": p.summary(rows),
        "comparison-mobile.svg": p.summary(rows, mobile=True),
        "compare.html": p.explorer(original, restricted, rows, k.forecast.sample.observations()),
    }
    return files


def write(output, files, check):
    for name, content in files.items():
        path = output / name
        if check:
            require(path.read_bytes() == content, f"regenerate {name}")
        else:
            path.write_bytes(content)


def publish(*, git=False, grids=False, refit=False, check=False):
    chosen, refs, stats, _ = verify.read("known", git=git, grids=grids, refit=refit)
    write(s.HERE, assemble(chosen, refs, stats), check)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("git", "grids", "refit", "check"):
        parser.add_argument("--" + flag, action="store_true")
    publish(**vars(parser.parse_args()))
    print("132 paired predictions")
