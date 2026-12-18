"""Summarize one-CPU jobs using within-round ratios and the predeclared controls."""

import json
from statistics import median

from docs.benchmarks.development296.study import ARMS, inputs
from docs.benchmarks.development353.analysis import compare, fmt
from docs.benchmarks.development354.study import CASES, HERE, SEED

CLOCKS = {"wall": "FITS to RGBA", "normalize": "ImageNormalize", "color": "Colormap"}
GUIDE = "Aperture photometry"
PIXELS = 4128 * 2080


def read(name):
    return json.loads((HERE / name).read_bytes())


def sample(task):
    d = read(task + ".json")
    runs = d["rounds"][1:]
    result = {}
    for clock in ["wall"] if task == "guide" else CLOCKS:
        series = {k: [g["entries"][k][clock] for g in runs] for k in ARMS}
        result[clock] = compare(series, SEED)
    result["wall"].update(
        cpu={k: median(g["entries"][k]["cpu"] for g in runs) / 1e9 for k in ARMS},
        rss={k: d["audit"][k]["rss"] / 1024 for k in ARMS},
    )
    return result


def study():
    return {task: sample(task) for task in CASES}


def description(task):
    if task == "guide":
        return "35 blocks · 4 renders"
    n = len(inputs(task))
    return f"{n} frame{'s' if n > 1 else ''} · {n * PIXELS / 1e6:.1f} M pixels"


def report():
    result = study()
    d = read("guide.json")
    print(f"""# Astropy image rendering

[Charts](README.md) · [Protocol](METHOD.md) · [Parity](PROOF.md) ·
[Timed revision](https://github.com/BowangLan/rastropy/tree/{d["host"]["revision"]}) ·
[Hosted jobs](https://github.com/BowangLan/rastropy/actions/runs/{d["job"]})

Each row shows median elapsed milliseconds after warmup. Stock and
repeat run unmodified astronomy packages. Prior enables Gaussian
rendering for the guide or FITS acceleration for the frames, plus
display percentiles in both. Current adds only
`accelerate_image_rendering()`. All arms use one logical CPU.
Only the 35-block guide counts towards the ten-project comparison.

|Job and records|Rounds|Processor|Stock|Repeat|Prior|Current|
|---|---:|---|---:|---:|---:|---:|""")

    def times(r, key="times", scale=1e3):
        return "|".join(f"{scale * r[key][k]:,.3f}" for k in ARMS)

    for task, row in result.items():
        host = read(task + ".json")["host"]["model"]
        print(f"|[{description(task)}]({task}.json)|{CASES[task]}|{host}|{times(row['wall'])}|")
    print("""
## Inside the detector jobs

These clocks sum the individual calls over all exposures and already
contribute to the full times above. The complete operation starts with
FITS input and ends with all color planes ready for a viewer. The
optional PNG encoder in the example runs outside this benchmark.

|Call|Sample|Stock|Repeat|Prior|Current|
|---|---|---:|---:|---:|---:|""")
    for k in ("normalize", "color"):
        for task, row in result.items():
            if task != "guide":
                print(f"|{CLOCKS[k]}|{description(task)}|{times(row[k])}|")
    print("""
## Paired estimates

Each ratio is the median within matched rounds, with a 95% bootstrap
interval from 10,000 draws. An unstable stock repeat withholds both
speed claims. Ratios remain in the table. A change under 5% is
inconclusive even if the interval excludes one.

|Task|Sample|Stock / current|Prior / current|Stock / repeat|vs stock|vs prior|
|---|---|---|---|---|---|---|""")
    for k, label in CLOCKS.items():
        for task, row in result.items():
            if k in row:
                v = row[k]
                ratios = "|".join(fmt(v[which]) for which in ("stock", "extra", "control"))
                print(
                    f"|{GUIDE if task == 'guide' else label}|{description(task)}|{ratios}|"
                    f"{v['decision']}|{v['incremental']}|"
                )
    print("""
## Resources

CPU times are process medians in milliseconds. RSS is the high-water
mark in MiB from a separate fresh audit process per configuration.

|Metric|Sample|Stock|Repeat|Prior|Current|
|---|---|---:|---:|---:|---:|""")
    for key, label, factor in (("cpu", "CPU", 1e3), ("rss", "Peak RSS", 1)):
        for task, row in result.items():
            print(f"|{label}|{description(task)}|{times(row['wall'], key, factor)}|")


if __name__ == "__main__":
    report()
