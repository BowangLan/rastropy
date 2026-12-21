"""Show exactly when one line changes, and when the analysis code also changes."""

import argparse
import json

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.figures import Figure
from docs.benchmarks.wise_batch import report, study


def claim(q):
    if q["status"] == "Withheld":
        return "Noisy repeats"
    if q["status"] == "Inconclusive":
        return q["status"]
    if q["status"] == "Faster":
        return f"{q['ratio'][0]:.2f}× faster"
    require(q["status"] == "Slower", "decision")
    return f"{100 * (1 / q['ratio'][0] - 1):.1f}% slower"


def chart(data, mobile=False):
    width, height, pad = (412, 894, 17) if mobile else (962, 755, 30)
    f = Figure(
        width,
        height,
        "Astropy and Rastropy in two WISE searches",
        "Within each pair only the fitting function changes. "
        "The second pair also batches the review for both solvers.",
    )
    end = width - pad
    f.text(pad, 31, "WISE   /   CPU TIME   ·   LOWER IS BETTER", 13, 690, "muted")
    f.text(pad, 70, "Same fits, less time", 28 if mobile else 32, 770)
    f.text(pad, 101, "Compare solvers within a pair.", 16 if mobile else 18, 500, "muted")
    if not mobile:
        for j, (name, style) in enumerate((("Astropy", "stock"), ("Rastropy", "rust"))):
            x = width - 311 + 146 * j
            f.bar(x, 52, 17, 17, style, 3)
            f.text(x + 26, 67, name, 17, 680)
    groups = [
        ("hosts", "823 hosts · FITS to CSV", "317,755 exposures · 1,610 fits"),
        ("injections", "Flare injection test", "28,898 light curves · 57,154 fits"),
    ]
    for j, (group, title, caption) in enumerate(groups):
        y = (148 + 355 * j) if mobile else (151 + 286 * j)
        f.text(pad, y, title, 20 if mobile else 23, 730)
        if mobile:
            f.text(pad, y + 25, caption, 15, 480, "muted")
        else:
            f.text(end, y, caption, 17, 500, "muted", "end")
        pairs = data[group]["pairs"]
        scale = max(
            pairs[k]["metrics"]["total"]["cpu"][arm]
            for k in ("solver", "solver_batch")
            for arm in ("a", "b")
        )
        for i, (key, label) in enumerate(
            (("solver", "Review one by one"), ("solver_batch", "Batched review"))
        ):
            metric = pairs[key]["metrics"]["total"]["cpu"]
            top = y + (61 if mobile else 39) + (103 if mobile else 88) * i
            f.text(pad, top, label, 15 if mobile else 17, 680)
            f.text(end, top, claim(metric), 16 if mobile else 18, 710, "hit", "end")
            left = pad + (81 if mobile else 97)
            right = end - (75 if mobile else 87)
            for n, (name, arm, style) in enumerate(
                (("Astropy", "a", "stock"), ("Rastropy", "b", "rust"))
            ):
                seconds = metric[arm]
                require(0 < seconds <= scale, "comparison scale")
                size = 14 if mobile else 16
                ypos = top + (29 + 26 * n if mobile else 25 + 23 * n)
                f.text(pad, ypos, name, size, 650, style)
                f.bar(left, ypos - 12, (right - left) * seconds / scale, 13, style)
                text = f"{seconds * 1000:,.0f} ms" if group == "hosts" else f"{seconds:.2f} s"
                f.text(end, ypos, text, size, 650, "ink", "end")
        sub = pairs["batch_rust"]["metrics"]["total"]["cpu"]
        f.text(
            pad,
            y + (258 if mobile else 215),
            "Batching with Rastropy",
            15 if mobile else 17,
            500,
            "muted",
        )
        f.text(
            end, y + (258 if mobile else 215), claim(sub), 15 if mobile else 17, 680, "ink", "end"
        )
        f.line(pad, y + (283 if mobile else 239), end, y + (283 if mobile else 239))
    if mobile:
        f.text(pad, height - 64, "Blue and red use identical review code", 14, 520, "muted")
        f.text(pad, height - 41, "within a pair. Batching changes the analysis.", 14, 520, "muted")
        f.text(pad, height - 18, "Each task has its own scale.", 14, 520, "muted")
    else:
        f.text(
            pad,
            height - 37,
            "Speedups compare solvers with the same review code. Each task has its own scale.",
            17,
            500,
            "muted",
        )
    return f.svg()


def artifacts(results):
    data = report.compact(results)
    raw = json.dumps(data, allow_nan=False, sort_keys=True, separators=(",", ":"))
    template = (study.HERE / "explorer.html").read_text()
    require(template.count("%%DATA%%") == 1 and "<" not in raw, "inline data")
    return {
        "REPORT.md": report.time_table(results),
        "visits.csv": report.visits(results),
        "comparison.svg": chart(data),
        "comparison-mobile.svg": chart(data, True),
        "compare.html": template.replace("%%DATA%%", raw),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    cli.add_argument("--git", action="store_true")
    args = cli.parse_args()
    files = artifacts(report.load(git=args.git))
    for name, record in files.items():
        path = study.HERE / name
        if args.check:
            require(path.read_bytes() == record.encode(), name)
        else:
            path.write_bytes(record.encode())
        print(name, len(record))
