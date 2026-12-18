"""Read the paired M17 records and summarize the nested and independent clocks."""

import json

from docs.benchmarks.development352.analysis import LABELS, TIERS, analyze, record_ratio
from docs.benchmarks.development356 import method
from docs.benchmarks.development356.run import ARMS, HERE

NAMES = dict(
    wall="Complete job",
    first="First coadd",
    final="Final coadd",
    exports="Save three plots",
    color="Colorizer.to_rgba",
)


def summarize(doc):
    result = analyze(doc)

    # Reuse exactly the same pairing, resamples and decision thresholds for
    # both additional clocks. The copy leaves the archived observations alone.
    def extra(field):
        def replace(row):
            render = row["render"]
            ns = render["wall"] if field == "color" else sum(render["saves"].values())
            return dict(row, clocks=dict(row["clocks"], wall=ns))

        rounds = [
            dict(g, entries={a: replace(row) for a, row in g["entries"].items()})
            for g in doc["rounds"]
        ]
        return analyze(dict(doc, rounds=rounds))["wall"]

    if doc["plan"]["tier"] == "super":
        result["exports"] = extra("exports")
    result["color"] = extra("color")
    result["peak"] = {
        a: max(g["entries"][a]["render"]["peak"] for g in doc["rounds"][1:]) / 1024 for a in ARMS
    }
    return result


def records():
    return {t: json.loads((HERE / f"{t}.json").read_bytes()) for t in TIERS}


def results():
    return {t: summarize(doc) for t, doc in records().items()}


def rows(data):
    for t, label in zip(TIERS, LABELS, strict=True):
        for key, title in NAMES.items():
            if key in data[t]:
                yield label, title, data[t][key]


def main():
    docs = records()
    data = {t: summarize(doc) for t, doc in docs.items()}
    plan = docs["super"]["plan"]
    print(f"""# M17 with Rust color conversion

[Source](https://github.com/BowangLan/rastropy/tree/{plan["host"]["revision"]}) ·
[Hosted jobs](https://github.com/BowangLan/rastropy/actions/runs/{plan["run"]}) ·
[Protocol](METHOD.md) · [Correctness](PROOF.md)

The eight-tile job includes three coadds and three file exports. Their
clocks overlap the complete job. The smaller reductions include two
coadds and no exports. The initial Colorizer clock includes a first rendering import only in
the previous configuration. Use the preloaded comparison below for repeated
calls. This initial clock runs separately after
the original arrays and files have passed verification. Each size ran
on its own host with one logical CPU. All input files were local.

## Median elapsed seconds over eight rounds

Stock and repeat use unmodified Astropy, Reproject and Matplotlib.
For the reductions, previous uses the bounded WCS settings and current
adds image rendering. For the separate Colorizer calls, previous uses
Rust palette lookup and current adds fused scaling. Compare within rows.

| Input | Clock | Stock | Repeat | Previous | Current |
|---|---|---:|---:|---:|---:|""")
    for label, title, row in rows(data):
        times = " | ".join(f"{row['seconds'][arm]:.6f}" for arm in ARMS)
        print(f"| {label} | {title} | {times} |")
    for key, desc in (
        ("ratios", "Paired speedups with 95% bootstrap intervals"),
        ("exact", "Sensitivity to all 16,777,216 ordered resamples"),
    ):
        print(f"\n## {desc}\n")
        if key == "ratios":
            print(
                "Ratios are medians of paired times. Each decision compares current\n"
                "with the indicated baseline. An unstable stock repeat withholds both\n"
                "claims. Raw ratios remain visible for diagnosis.\n"
            )
        else:
            print(
                "Quantiles of the exact resampling distribution are a sensitivity\n"
                "check. The 10,000-draw decisions above govern all charts.\n"
            )
        print(
            "| Input | Clock | Stock / repeat | Stock / current | "
            "Previous / current | vs stock | vs previous |"
        )
        print("|---|---|---|---|---|---|---|")
        for label, title, row in rows(data):
            intervals = " | ".join(map(record_ratio, row[key]))
            verdicts = " | ".join(row["decisions" if key == "ratios" else "exact_decisions"])
            print(f"| {label} | {title} | {intervals} | {verdicts} |")
    print("""
## CPU and memory

Each entry shows median job CPU seconds and two maximum RSS readings
in MiB. The first peak includes setup and verification. The second
includes the extra color calculation. Both cover the scored visits.

| Data | CPU | Stock | Repeat | Previous | Current |
|---|---|---|---|---|---|""")
    for t, label in zip(TIERS, LABELS, strict=True):
        v = data[t]
        host = docs[t]["plan"]["host"]["model"]
        cells = " | ".join(
            f"{v['cpu'][a]:.3f} / {v['rss'][a]:.1f} / {v['peak'][a]:.1f}" for a in ARMS
        )
        print(f"| [{label}]({t}.json) | {host} | {cells} |")


if __name__ == "__main__":
    main()
    method.report()
