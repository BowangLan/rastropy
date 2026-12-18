"""Render the three ZTF input sizes from paired measurements."""

import argparse
import json
import re

from docs.benchmarks.development343.analysis import TASKS, rows
from docs.benchmarks.development343.measure import HERE
from scripts.benchmark_charts import chart


def plots(data):
    for task, title in TASKS.items():
        subset = [r for r in data if r["task"] == task]
        items = []
        for r in subset:
            ratio, lo, hi = r["stock"]
            stock, _, prior, current, *control = r["times"]
            note = {
                "Unstable": "Noisy repeat",
                "Inconclusive": "No clear gain",
                "Slower": "Slower",
                "Faster": "",
            }[r["decision"]]
            items.append(
                (
                    f"{r['n']:,} positions",
                    "list(degrees)" if task == "iteration" else "Parquet to Galactic coordinates",
                    dict(
                        stock=stock,
                        scoped=current,
                        previous=prior,
                        baseline=control[0] if control else None,
                        ratio=ratio if r["stable"] else None,
                        low=lo,
                        high=hi,
                        note=note,
                    ),
                )
            )
        yield task, title, items


def save(path, content, check):
    if not check:
        path.write_bytes(content.encode())
    elif path.read_bytes() != content.encode():
        raise ValueError(f"Refresh {path} from the archived timings")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--check", action="store_true")
    check = p.parse_args().check
    data = [r for r in rows() if r["task"] in TASKS]
    for k, title, items in plots(data):
        for mobile in (False, True):
            path = HERE / (k + ("-mobile" if mobile else "") + ".svg")
            content = chart(
                title,
                items,
                mobile,
                show_saved=True,
                previous_label="Prior",
                baseline_label="Array" if k == "total" else None,
            )
            save(path, content, check)
        if check:
            guide = (HERE / "README.md").read_text()
            alt = re.search(rf'src="{k}\.svg" alt="([^"]+)"', guide)
            labels = [f"{r['ratio']:.2f}×" for _, _, r in items if r["ratio"] is not None]
            if not alt or re.findall(r"[\d.]+×", alt[1]) != labels:
                raise ValueError("Update the chart description for " + k)
    path = HERE / "compare.html"
    start = '<script id="measurements" type="application/json">\n'
    a, b = path.read_text().split(start)
    _, c = b.split("</script>", 1)
    save(path, a + start + json.dumps(data, indent=2, allow_nan=False) + "\n</script>" + c, check)


if __name__ == "__main__":
    main()
