"""Make a CPU and wall comparison for the three completed AVX-512 allocations."""

import argparse
import csv
import io
import json
from html import escape
from statistics import median

from docs.benchmarks.bls_wide import study, verify
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.figures import Figure

NAMES = {
    "all": "All four searches",
    "likelihood": "Equal · likelihood",
    "snr": "Equal · depth SNR",
    "weighted_likelihood": "Errors · likelihood",
    "weighted_snr": "Errors · depth SNR",
}
CPUS = ("AMD EPYC 9V74", "Intel Xeon 8573C · A", "Intel Xeon 8573C · B")
CLOCKS = {"cpu": "CPU", "wall": "Elapsed"}
URL = "https://github.com/BowangLan/rastropy/actions/runs/" + str(verify.RUN)


def samples(machine, key, clock):
    names = study.SETTINGS if key == "all" else [key]
    return {
        arm: [
            sum(r["timings"][n][clock] for n in names)
            for r in machine["visits"]
            if r["round"] > 0 and r["arm"] == arm
        ]
        for arm in study.ARMS
    }


def ratio(v):
    return " – ".join(f"{n:.3f}" for n in v[1:])


def graphic(machines, mobile=False):
    """Compare interval locations on a common linear speedup scale."""
    w, h, x = (412, 919, 19) if mobile else (960, 837, 28)
    f = Figure(
        w,
        h,
        "Where did wider vectors save time?",
        "Paired CPU ratios for two Rust builds on three x86-64 machines. "
        "Both error-weighted searches cleared the speed threshold on every machine.",
    )
    f.text(x, 33, "ZTF    /    33 STARS     •     TWO RUST BUILDS", 13, 700, "muted")
    f.text(x, 69, "Wider eclipse searches", 25 if mobile else 30, 750)
    f.text(x, 99, "AVX2 time ÷ AVX-512 time on one CPU", 16 if mobile else 19, 480)
    if not mobile:
        f.text(w - x, 69, "2,162,688 trials per pass", 18, 650, "muted", "end")
        f.text(276, 148, "AVX2", 14, 650, "muted", "end")
        f.text(380, 148, "AVX-512", 14, 650, "muted", "end")
        f.text(w - x, 148, "Result", 14, 650, "muted", "end")
    left, right = (197, 374) if mobile else (445, 758)

    def point(r):
        return left + (r - 1.0) / 0.15 * (right - left)

    for j in range(4):
        pos = point(1.0 + j * 0.05)
        f.text(pos, 146, f"{1 + j * 0.05:.2f}×", 13 if mobile else 15, 600, "muted", "middle")
    for i, machine in enumerate(machines):
        top = (178 if mobile else 183) + i * (216 if mobile else 188)
        f.text(x, top, CPUS[i], 17 if mobile else 19, 750)
        step = 33 if mobile else 28
        for j in range(4):
            pos = point(1.0 + j * 0.05)
            f.line(pos, top + 12, pos, top + step * 5 + 8)
        for j, (key, label) in enumerate(NAMES.items()):
            y = top + (j + 1) * step
            item = machine["estimates"][key]["cpu"]
            color = "hit" if item["decision"] == "Faster" else "fill"
            f.text(x, y + 5, label, 15 if mobile else 16, 740 if not j else 450)
            a, b = (item["median"][k] for k in ("avx2", "wide"))
            if not mobile:
                for end, seconds in ((276, a), (380, b)):
                    f.text(end, y + 5, f"{seconds:.3f} s", 15, 560 if not j else 450, "ink", "end")
            if item["decision"] != "Withheld":
                center, lo, hi = map(point, item["ratio"])
                require(left <= lo <= center <= hi <= right, "chart limits")
                f.bar(lo, y - 2, hi - lo, 4, color)
                f.dot(center, y, 6, color)
            if not mobile:
                desc = (
                    f"{item['ratio'][0]:.3f}×" if item["decision"] == "Faster" else item["decision"]
                )
                f.text(w - x, y + 5, desc, 15, 690, "hit" if color == "hit" else "muted", "end")
    f.line(x, h - 77, w - x, h - 77)
    for offset, color, word in ((0, "hit", "Faster"), (110, "fill", "Inconclusive")):
        f.dot(x + offset + 6, h - 52, 6, color)
        f.text(x + offset + 19, h - 47, word, 15, 650)
    text = (
        "Median and 95% interval across eight rounds"
        if mobile
        else ("Dots show medians over eight rounds. Lines show 95% bootstrap intervals.")
    )
    f.text(x, h - 18, text, 14 if mobile else 16, 480, "muted")
    return f.svg()


def report(machines):
    page = [
        "# Eight matched rounds per machine",
        "",
        "[Methods](METHOD.md) · [Jobs](records.json) · [All recorded times](visits.csv)",
        "",
        "The primary result sums time across all four settings inside each worker, then takes "
        "paired ratios. Other rows check individual settings. Times are medians in seconds. "
        "Ratios compare AVX2 with AVX-512. Control columns show the 95% intervals for each "
        "implementation against its repeat. Every job used one logical CPU.",
        "",
    ]
    for i, m in enumerate(machines):
        page.extend(
            [
                f"## [{CPUS[i]}]({URL}/job/{verify.JOBS[i]})",
                "",
                "Full CPU identifier `" + m["header"]["host"]["model"] + "`. "
                f"{m['tests']} native tests passed. [Journal](evidence/host{i}/journal.jsonl) · "
                f"[Reference arrays and masks, by digest](evidence/host{i}/cases00.json.xz)",
                "",
            ]
        )
        for clock, name in CLOCKS.items():
            page += [
                f"### {name} time",
                "",
                "| Settings | AVX2 | AVX-512 | Speed ratio (95%) | AVX2 repeat | AVX-512 repeat "
                "| Time saved in ms (95%) | Result |",
                "|---|---:|---:|---:|---:|---:|---:|---|",
            ]
            for k, label in NAMES.items():
                r = m["estimates"][k][clock]
                a, b = (r["median"][v] for v in ("avx2", "wide"))
                lo, hi = (ratio(r["checks"][v]) for v in ("avx2", "wide"))
                change = (
                    f"{r['ratio'][0]:.4f} ({ratio(r['ratio'])})"
                    if r["decision"] != "Withheld"
                    else "—"
                )
                c, lower, upper = (v * 1000 for v in r["saving"])
                page.append(
                    f"| {label} | {a:.4f} | {b:.4f} | {change} | {lo} | {hi} | "
                    f"{c:.1f} ({lower:.1f} – {upper:.1f}) | {r['decision']} |"
                )
            page.append("")
        page += ["| Scored processes | Median peak MiB | Highest peak MiB |", "|---|---:|---:|"]
        for arm in study.ARMS:
            v = [r["kib"] / 1024 for r in m["visits"] if r["arm"] == arm and r["round"] > 0]
            page.append(f"| {arm} | {median(v):.1f} | {max(v):.1f} |")
        page += [
            "",
            "Process peak includes imports and validation. `control` repeats `avx2` "
            "and `repeat` repeats `wide`.",
            "",
        ]
    return "\n".join(page)


def visits(machines):
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    fields = [(k, c) for k in study.SETTINGS for c in CLOCKS]
    writer.writerow(
        [
            "allocation",
            "round",
            "arm",
            "pid",
            "kib",
            "avx512_periods",
            *(f"{k}_{c}_ns" for k, c in fields),
        ]
    )
    for i, m in enumerate(machines):
        for r in m["visits"]:
            writer.writerow(
                [
                    i,
                    r["round"],
                    r["arm"],
                    r["pid"],
                    r["kib"],
                    r["wide"],
                    *(r["timings"].get(k, {}).get(c) for k, c in fields),
                ]
            )
    return buf.getvalue()


def page(machines):
    payload = [
        dict(
            name=name,
            stats=m["estimates"],
            visits={k: {c: samples(m, k, c) for c in CLOCKS} for k in NAMES},
        )
        for name, m in zip(CPUS, machines, strict=True)
    ]
    fields = "".join(f'<option value="{k}">{escape(v)}</option>' for k, v in NAMES.items())
    data = json.dumps(payload, sort_keys=True, allow_nan=False, separators=(",", ":"))
    return (
        (study.HERE / "explorer.html")
        .read_text()
        .replace("%%KEYS%%", fields)
        .replace("%%DATA%%", data)
    )


def artifacts(machines):
    require(verify.qualify(machines) and len(machines) == 3, "qualified trial")
    for m, label in zip(machines, CPUS, strict=True):
        require(
            m["hardware"]["eligible"] and label.split()[2] in m["hardware"]["models"][0],
            "CPU label",
        )
    return {
        "REPORT.md": report(machines),
        "visits.csv": visits(machines),
        "compare.html": page(machines),
        "comparison.svg": graphic(machines),
        "comparison-mobile.svg": graphic(machines, True),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--git", action="store_true")
    cli.add_argument("--check", action="store_true")
    opts = cli.parse_args()
    for name, value in artifacts(verify.read(git=opts.git)).items():
        path = study.HERE / name
        if opts.check:
            require(path.read_bytes() == value.encode(), name)
        else:
            path.write_bytes(value.encode())
        print(name, len(value))
