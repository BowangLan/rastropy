"""Generate time pairs and recovery statements directly from complete eclipse grids."""

import argparse
import json

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.folds import fold
from docs.benchmarks.eclipse_grid.verify import (
    ARMS,
    HERE,
    JOBS,
    PROJECT,
    RUN,
    analyze,
    check_result,
    read,
)
from scripts.paired_bars import elapsed

LABELS = dict(j1637="ZTF J1637+4917", short="Short-period injection", long="Long-period injection")


def fmt(x, digits=2):
    center, low, high = x
    return f"{center:.{digits}f} [{low:.{digits}f}, {high:.{digits}f}]"


def chart_rows(observations):
    rows = []
    for key, doc in observations.items():
        item = doc["science"]
        score = analyze(doc)["wall"]
        n, m, _ = item["sizes"]
        err = item["ties"][0]["steps"]
        detail = f"{n} epochs · {m:,} periods"
        metric = f"{'Hit' if item['recovered'] else 'Miss'} · {err:.2f} steps to first peak"
        rows.append(
            dict(
                id=key,
                label=LABELS[key],
                detail=detail,
                scopes=[metric],
                times=dict(
                    stock=score["median"]["stock"] * 1e3, current=score["median"]["rust"] * 1e3
                ),
                score=dict(
                    paired=score["ratio"],
                    stable=score["decision"] != "Withheld",
                    decision=score["decision"],
                ),
            )
        )
    return rows


def report(observations):
    out = [
        "# Repeated full-grid eclipse searches",
        "",
        "[Conclusions](README.md) · [Protocol](METHOD.md) · [Verifier](verify.py)",
        "",
        "One unscored warm-up and eight scored rounds per configuration per source. "
        "Medians and paired differences are in seconds. Brackets show 95% within-run "
        "intervals from resampling complete matched rounds. Each case has its own "
        "host. Keep the observational case and synthetic injections separate.",
        "",
        "| Search | Clock | Astropy | Repeat | Rastropy | Repeat "
        "| Paired ratio | Paired seconds saved | Decision |",
        "|---|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for key, doc in observations.items():
        stats = analyze(doc)
        for clock in ("wall", "cpu"):
            row = stats[clock]
            times = " | ".join(f"{row['median'][a]:.4f}" for a in ARMS)
            out.append(
                f"| {LABELS[key]} | {clock} | {times} | {fmt(row['ratio'])} "
                f"| {fmt(row['saving'])} | {row['decision']} |"
            )
    out += [
        "",
        "Both repeat intervals must stay within 0.95–1.05 for each speed comparison. "
        "RSS is the maximum observed process peak across the eight scored visits, "
        "including input arrays and setup.",
        "",
        "| Search | Clock | Astropy ÷ repeat | Rastropy ÷ repeat |",
        "|---|---|---:|---:|",
    ]
    for key, doc in observations.items():
        stats = analyze(doc)
        for clock in ("wall", "cpu"):
            checks = stats[clock]["checks"]
            out.append(
                f"| {LABELS[key]} | {clock} | "
                f"{fmt(checks['stock'], 4)} | {fmt(checks['rust'], 4)} |"
            )
    out += [
        "",
        "| Search | Astropy MiB | Repeat | Rastropy MiB | Repeat |",
        "|---|---:|---:|---:|---:|",
    ]
    for key, doc in observations.items():
        stats = analyze(doc)
        text = " | ".join(f"{stats['peak'][a][1]:.2f}" for a in ARMS)
        out.append(f"| {LABELS[key]} | {text} |")
    for key, doc in observations.items():
        s = doc["science"]
        link = f"{PROJECT}/actions/runs/{RUN}/job/{JOBS[key]}"
        n, m, w = s["sizes"]
        differences = check_result(key, doc)
        historic = (
            ", ".join(differences) + " differed from the exploratory output."
            if differences
            else "All nine array and mask fingerprints also match the exploratory run."
        )
        out += [
            "",
            f"## {LABELS[key]}",
            "",
            f"[Raw matched visits]({key}.json) · [Hosted job]({link}) · {doc['host']['model']}",
            "",
            f"{n} observations spanning {s['baseline_days']:.6f} days. "
            f"{m:,} trial periods and {w} durations. Reference period {s['truth']:.8f} days. "
            f"Frequency step {s['df']:.11g} per day. The first maximum "
            f"{'passed' if s['recovered'] else 'missed'} the one-step recovery test. "
            f"The winning mask contains {s['inside']} observations. All 36 visits "
            f"returned identical fitted arrays, ties and masks. {historic}",
            "",
            "| Zero-based index | Days | Error in frequency steps | Same mask as first |",
            "|---:|---:|---:|---|",
        ]
        for peak in s["ties"]:
            same = "yes" if peak["mask"] == s["sha256"]["mask"] else "no"
            out.append(
                f"| {peak['index']:,} | {peak['days']:.15f} | {peak['steps']:.6f} | {same} |"
            )
        out += [
            "",
            "| Round | Order | Astropy (s) | Repeat | Rastropy (s) | Repeat |",
            "|---|---|---:|---:|---:|---:|",
        ]
        for i, frame in enumerate(doc["rounds"]):
            visits = {v["arm"]: v for v in frame["visits"]}
            order = " → ".join(visits.keys())
            values = " | ".join(f"{visits[a]['wall'] / 1e9:.6f}" for a in ARMS)
            out.append(f"| {i or 'Warm-up'} | {order} | {values} |")
    return "\n".join(out) + "\n"


def explorer(observations):
    cases = {}
    for key, doc in observations.items():
        science = doc["science"]
        cases[key] = dict(
            label=LABELS[key],
            clocks=analyze(doc),
            sizes=science["sizes"],
            recovered=science["recovered"],
            **fold(key, science),
        )
    data = json.dumps(cases, allow_nan=False, separators=(",", ":"))
    template = (HERE / "explorer.html").read_text()
    require("<" not in data and template.count("@RECORDS@") == 1, "data embedding")
    return template.replace("@RECORDS@", data)


def files():
    require(set(LABELS) == set(JOBS), "missing case")
    observations = {name: read(name) for name in LABELS}
    rows = chart_rows(observations)
    out = {"REPORT.md": report(observations), "compare.html": explorer(observations)}
    for small in (False, True):
        title = "Full eclipse searches" if small else "One CPU, millions of trial periods"
        sub = (
            "A hit is within one frequency step."
            if small
            else (
                "Both methods pick the same first maximum. A hit "
                "is within one frequency step of the reference."
            )
        )
        out["elapsed-mobile.svg" if small else "elapsed.svg"] = elapsed(rows, title, sub, small)
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    mode = parser.parse_args()
    for name, content in files().items():
        if mode.check:
            require((HERE / name).read_bytes() == content.encode(), name)
        else:
            (HERE / name).write_text(content)
        print(name)
