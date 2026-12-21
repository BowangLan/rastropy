"""Report coverage and signed contrasts alongside the timing qualification."""

from docs.benchmarks import phase_coverage
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_update import analysis as a
from docs.benchmarks.eclipse_update import study, verify
from docs.benchmarks.keller_sample.verify import PROJECT


def signed(x):
    return "—" if x is None else f"{x:+.4f}"


def joined(names):
    return " · ".join(names) or "—"


def interval(x, digits=2):
    return f"{x[0]:.{digits}f} [{x[1]:.{digits}f}, {x[2]:.{digits}f}]"


def scope(r):
    pair = r["contrasts"][0]
    lines = [
        "# Forecasts from two local eclipse fits",
        "",
        "[Study plan](METHOD.md) · [All 99 predictions](predictions.csv) · "
        "[Timing visits](visits.csv) · [Two fits per star](fits.csv)",
        "",
        "## Does the updated window select fainter observations?",
        "",
        f"The mean change in contrast was **{signed(pair['delta'])}** over 33 known binaries. "
        f"Adding 2020–23 data raised the score on **{pair['higher']}**, lowered it on "
        f"**{pair['lower']}** and left **{pair['same']}** unchanged. On the {pair['common']} "
        "stars with at least five points inside and five outside both predicted windows, "
        f"the mean change was **{signed(pair['common_delta'])}**.",
        "",
        "We score each star on its own 2024–25 detections. A score of +1 means every "
        "observation inside the predicted eclipse was fainter than every one outside. "
        "A score of −1 means every comparison went the other way. Equal magnitudes "
        "contribute zero. The all-star average assigns zero to an ineligible prediction. "
        "A change can reflect a difference in coverage as well as brightness.",
        "",
        "| Prediction | Mean contrast | Eligible / 33 | Positive / 33 | Phase test / 33 | "
        "Period matches / 15 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for k, c in r["counts"].items():
        lines.append(
            f"| {k.title()} | {signed(c['contrast'])} | {c['eligible']} | {c['nonzero']} "
            f"| {c['supported']} | {c['matches']} |"
        )
    lines.extend(
        [
            "",
            "The original prediction uses the first maximum of the two full discovery grids. "
            "The refined and updated fits both search at 64 times the frequency density in "
            "one neighborhood of that same maximum. Only the updated fit uses additional dates. "
            "A period match is within one original frequency step of the published value "
            "for an in-range binary in Keller Table 1. Its phase can still be wrong.",
            "",
            "| End minus start | Mean | Higher | Equal | Lower | Eligible in both | "
            "Mean on those stars |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for x in r["contrasts"]:
        lines.append(
            f"| {x['end'].title()} − {x['start']} | {signed(x['delta'])} | {x['higher']} "
            f"| {x['same']} | {x['lower']} | {x['common']} | {signed(x['common_delta'])} |"
        )
    lines.extend(["", "| Change | Period matches gained | Period matches lost |", "|---|---|---|"])
    for x in r["contrasts"]:
        lines.append(
            f"| {x['start'].title()} → {x['end']} | {joined(x['gains'])} | {joined(x['losses'])} |"
        )
    return lines


def outcomes(r):
    lines = [
        "## All forecasts in catalog order",
        "",
        "Dashes mark forecasts with inadequate coverage or duration. The difference uses "
        "the all-star convention. The last two columns give the number of evaluation "
        "observations inside each prediction and the period matches in the primary set. "
        "O, R and U refer to original, refined and updated in that order.",
        "",
        "| Star | Original | Refined | Updated | Updated − refined | Inside O / R / U | "
        "Period matches |",
        "|---|---:|---:|---:|---:|---:|---|",
    ]
    for row in r["rows"]:
        fits = list(row["fits"].values())
        p = [f["phase"] for f in fits]
        values = [signed(x["contrast"]) if x["eligible"] else "—" for x in p]
        inside = " / ".join("—" if x["inside"] is None else str(x["inside"]) for x in p)
        matches = " ".join(k for k, f in zip("ORU", fits, strict=True) if f["match"]) or "None"
        name = row["name"].replace("_", r"\_")
        delta = float(a.difference(row, *study.FITS))
        lines.append(
            f"| {name} | {' | '.join(values)} | {signed(delta)} | {inside} "
            f"| {matches if row['subset'] else 'Outside group'} |"
        )
    lines.extend(
        [
            "",
            "## Independent checks on the evaluation data",
            "",
            "We used 9,656 observations. A window must have a positive centered magnitude rank "
            "sum and enough coverage. We hold its duration fixed and rotate its center around "
            "the cycle. At most **1/1,980** of the cycle may yield equally strong or stronger "
            "evidence. The [phase calculation](../eclipse_selection/phases.py) integrates "
            "intervals with integer lengths after encoding the binary64 residues exactly. "
            "There was no optimization of phase on these data. Counts below are exclusive.",
            "",
            "| Prediction | Invalid duration | Coverage | Zero or negative | Rotation fraction "
            "too high | Passed | Passing stars |",
            "|---|---:|---:|---:|---:|---:|---|",
        ]
    )
    for key, v in r["counts"].items():
        cells = [
            v["reasons"].get(j, 0)
            for j in ("duration", "coverage", "direction", "phase fraction", "supported")
        ]
        require(sum(cells) == 33 and cells[-1] == v["supported"], "phase accounting")
        lines.append(
            f"| {key.title()} | {' | '.join(map(str, cells))} | {joined(v['supported_names'])} |"
        )
    lines.extend(
        [
            "",
            "| Prediction | Magnitude pairs | Tied pairs | Initial cuts | Final cuts | Both |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for key, v in r["counts"].items():
        lines.append(
            f"| {key.title()} | {v['pairs']:,} | {v['tied_pairs']:,} | {v['initial']} "
            f"| {v['post']} | {v['selected']} |"
        )
    lines.extend(
        [
            "",
            "Pair totals include windows with too few detections for a score. None of the "
            "cuts removes a target here. For each detection, twice its midrank minus N+1 "
            "equals its signed wins over all other detections. Summing over in-window "
            "detections cancels their comparisons with each other. This proves equality "
            "with the direct inside-versus-outside count, including ties. We independently "
            "count every pair and require exact agreement on the integer numerator. "
            "Differences, signs and means use rational arithmetic before presentation.",
            "",
            "The phase test assumes a uniform relative phase. Cadence, nondetections, "
            "aliases, source selection and stellar evolution all limit interpretation. "
            "This exploratory follow-up uses known labels and the same archival responses as "
            "the earlier analysis. Its detection counts cannot establish survey completeness "
            "or a false-alarm rate. See the [selection and limitations](METHOD.md).",
        ]
    )
    return lines


def costs(r, doc):
    measures = r["costs"]
    lines = [
        "## How long do the 66 fits take?",
        "",
        "Each visit reads the same two photometry files and discovery indices, "
        "validates the data, computes both local fits and writes the same CSV. "
        "These measurements include the masks and scope overhead. The global search, "
        "extra comparisons against Astropy and later photometry evaluation are separate.",
        "",
        "| Clock | Astropy | Rastropy | Seconds saved in paired rounds [95%] | "
        "Qualified speedup [95%] |",
        "|---|---:|---:|---:|---:|",
    ]
    for key in a.CLOCKS:
        m = measures[key]
        ratio = interval(m["ratio"]) + "×" if m["decision"] == "Faster" else m["decision"]
        saving = interval(m["saving"]) if m["decision"] != "Withheld" else "Withheld"
        lines.append(
            f"| {'CPU' if key == 'cpu' else 'Elapsed'} | {m['median']['stock']:.3f} s "
            f"| {m['median']['rust']:.3f} s | {saving} | {ratio} |"
        )
    lines.extend(
        [
            "",
            "The table gives medians. Ratios and differences are calculated within "
            "each matched round. The intervals use 10,000 paired bootstrap draws of eight "
            "rounds after the complete warmup. These describe repetitions of this workload "
            "on one host. We withhold a speed claim unless both repeat checks stay in "
            "[0.95, 1.05]. Peak process RSS includes verification and the warmup.",
            "",
            "| Method | CPU repeat | CPU primary / repeat | Elapsed repeat | Elapsed ratio "
            "| Peak MiB primary / repeat |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for key, other, name in (("stock", "control", "Astropy"), ("rust", "repeat", "Rastropy")):
        fields = [name]
        for clock in a.CLOCKS:
            m = measures[clock]
            fields.extend([f"{m['median'][other]:.3f} s", interval(m["checks"][key], 3)])
        rss = measures["rss"]
        fields.append(f"{rss[key] / 1024:.1f} / {rss[other] / 1024:.1f}")
        lines.append("| " + " | ".join(fields) + " |")
    machine = doc["host"]
    lines.extend(
        [
            "",
            f"One logical CPU on {machine['model']}. CPython 3.12.16, NumPy 2.5.5, "
            f"Astropy 7.2.4 and the [public x86-64 wheel](../../wheels.md). "
            f"See the [job]({PROJECT}/actions/runs/{verify.RUN}/job/{verify.JOB}), "
            f"[measured source]({PROJECT}/tree/{verify.REVISION}), [raw record](updated.json) "
            "and [independent verifier](verify.py).",
            "",
            f"On each visit we checked {r['trials']:,} periods and {r['maxima']:,} "
            f"maximum-power positions. There were {r['no_fit']:,} no-fit trials. "
            f"Of {r['fits']} calls to the public scope, {r['delegated']} delegated the whole "
            "call. The [no-fit rule](../eclipse_selection/completion/README.md) compares "
            "every defined field and the invalid locations while excluding uninitialized bytes. "
            "All visits agreed on the defined results, first maxima, ordered exposure "
            "membership and CSV bytes. This is empirical evidence for these data and builds. "
            "It establishes neither universal numerical parity nor physical correctness.",
        ]
    )
    return lines


def render(r, doc):
    limits = phase_coverage.explanation({k.title(): v for k, v in r["counts"].items()})
    return "\n".join([*scope(r), "", *outcomes(r), "", *limits, "", *costs(r, doc), ""])
