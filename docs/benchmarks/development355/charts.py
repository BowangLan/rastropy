"""Create desktop, mobile and standalone comparisons from the same records."""

import argparse
import json
import re

from docs.benchmarks.development353.charts import values
from docs.benchmarks.development355.analysis import COUNTS, HERE, TITLES, samples
from scripts.benchmark_charts import chart


def figures(data):
    for task, group in data.items():
        rows = list(enumerate(group))
        labels = {i: (row["name"], row["detail"]) for i, row in rows}
        yield task, TITLES[task], list(values(dict(rows), labels))


def alt(task, rows):
    label = "Astropy, prior Rastropy and current Rastropy for " + TITLES[task] + "."
    for name, _, result in rows:
        gain = result["ratio"]
        label += f" {name} " + (f"{gain:.2f}×." if gain is not None else "noisy repeat.")
    return label


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    def write(path, content):
        if args.check:
            if path.read_bytes() != content.encode():
                raise ValueError("Stale " + path.name)
        else:
            path.write_text(content)

    data = {task: list(samples(task)) for task in COUNTS}
    for task, title, rows in figures(data):
        for mobile in [False, True]:
            fig = chart(
                title,
                rows,
                mobile,
                seconds_at_ms=1000,
                previous_label="Prior",
                show_saved=True,
            )
            write(HERE / (task + ("-mobile" if mobile else "") + ".svg"), fig)
        if args.check:
            for folder in (HERE, HERE.parents[2]):
                doc = (folder / "README.md").read_text()
                stem = (HERE / task).relative_to(folder)
                if (
                    f'src="{stem}.svg" alt="{alt(task, rows)}"' not in doc
                    or f'srcset="{stem}-mobile.svg"' not in doc
                ):
                    raise ValueError("Stale or absent description " + str(stem))

    file = HERE / "compare.html"
    payload = json.dumps(data, indent=2, allow_nan=False, ensure_ascii=False)
    page, hit = re.subn(
        r'(<script id="timings" type="application/json">).*?(</script>)',
        lambda m: f"{m[1]}\n{payload}\n{m[2]}",
        file.read_text(),
        flags=re.S,
    )
    if hit != 1:
        raise ValueError("Expected exactly one data block")
    write(file, page)


if __name__ == "__main__":
    main()
