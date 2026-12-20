"""Generate both static chart sizes and a standalone launch comparison."""

import argparse
from html import escape

from docs.benchmarks.development358.analysis import HERE, read, rows
from scripts.benchmark_charts import chart


def alt(data):
    text = "Time from Python launch to exit. Astropy and Rastropy, respectively."
    for name, _, m in data:
        text += f" {name} {m['stock'] / 1000:.3f} s vs {m['scoped'] / 1000:.3f} s, "
        text += f"{m['ratio']:.2f}×." if m["stable"] else "ratio withheld."
    return text


def section(name, detail, row):
    tier = row["tier"]
    m = read(tier)["measurements"]
    largest = max(row[a] for a in ("stock", "scoped", "repeat"))
    unit, scale = ("s", 1000) if largest >= 1000 else ("ms", 1)
    lines = []
    for key, label in [("stock", "Astropy"), ("scoped", "Rastropy"), ("repeat", "Repeat")]:
        duration = row[key]
        lines.append(f"""<div class="row {key}">
<b>{label}</b><i aria-hidden="true"><span style="width:{100 * duration / largest:.5f}%"></span></i>
<b>{duration / scale:,.3f} {unit}</b></div>""")
    ratio = row["ratio"]
    score = f"{ratio:.2f}×" if ratio else "—"
    caption = row["note"] or f"{100 * (1 - 1 / ratio):.1f}% less time"
    speed = f"{row['low']:.3f}–{row['high']:.3f}×" if ratio else "withheld"
    _, low, high = row["control"]
    tail = "maps" if tier == "maps" else "sample.ecsv --tier " + tier
    args = f'examples/{m["script"]} "$PWD/Superset_DR12Q.fits" {tail}'
    cmd = "python -m rastropy " + " ".join("--scope " + k for k in row["scopes"])
    return f"""<article><header><div><b>{escape(name)}</b><small>{escape(detail)}</small></div>
<div><strong>{score}</strong><small>{caption}</small></div></header>
{chr(10).join(lines)}
<details><summary>Commands and checks</summary>
<pre class="stock">python {args}</pre>
<pre class="scoped">{cmd} {args}</pre>
<p>Run from a clone in the locked uv environment. Use a fresh output name each time.</p>
<p>95% intervals · speedup {speed} · stock / repeat {low:.3f}–{high:.3f}×</p>
<p>{row["calls"]} Rust calls during warmup · {m["observed"]["files"]} files per run ·
{m["observed"]["bytes"]:,} bytes · {escape(m["system"]["model"])}</p>
</details></article>"""


def page(data):
    template = (HERE / "template.html").read_text()
    return template.replace("ROWS", "\n".join(section(*entry) for entry in data))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    data = list(rows())
    products = {"compare.html": page(data)}
    for mobile in [False, True]:
        path = "scripts-mobile.svg" if mobile else "scripts.svg"
        products[path] = chart(
            "Python launch to exit", data, mobile, seconds_at_ms=1000, show_saved=True
        )
    for path, text in products.items():
        if args.check:
            if (HERE / path).read_bytes() != text.encode():
                raise ValueError("Stale " + path)
        else:
            (HERE / path).write_text(text)
    if args.check:
        for source in [HERE / "README.md", HERE.parents[1] / "script-benchmark.md"]:
            doc = source.read_text()
            if f'scripts.svg" alt="{alt(data)}"' not in doc or 'scripts-mobile.svg"' not in doc:
                raise ValueError("Stale description " + str(source))


if __name__ == "__main__":
    main()
