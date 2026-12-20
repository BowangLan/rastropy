"""Deterministic paired comparisons for the local script runner."""

import hashlib
import json
import random
import re
from html import escape
from itertools import permutations
from statistics import median

import numpy as np

ARMS = ("stock", "repeat", "rastropy")
SEED = 20261220
SAMPLES = 10000
LABELS = {"stock": "Astropy", "repeat": "Stock repeat", "rastropy": "Rastropy"}


def fingerprint(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, allow_nan=False).encode()).hexdigest()


def schedule(n):
    # Every complete block has all six orders. Each arm appears twice per position.
    rng = random.Random(SEED)
    for _ in range(n // 6):
        orders = list(permutations(ARMS))
        rng.shuffle(orders)
        yield from orders


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _integer(n):
    return type(n) is int and 0 <= n < 2**63


def _digest(value):
    return isinstance(value, str) and re.fullmatch("[a-f0-9]{64}", value)


def _validate_profile(info, versions):
    _require(
        info["schema"] == 1
        and info["outcome"] == "completed"
        and _integer(info["elapsed_ns"])
        and info["elapsed_ns"] > 0
        and info["runtime"]["versions"] == versions
        and info["scopes"] == info["dispatch"] == [],
        "invalid stock profile",
    )
    _require(isinstance(info["operations"], list), "profile operations")
    for row in info["operations"]:
        _require(
            isinstance(row["operation"], str)
            and row["operation"]
            and _integer(row["calls"])
            and row["calls"] > 0
            and _integer(row["inclusive_ns"])
            and _integer(row["self_ns"])
            and row["self_ns"] <= row["inclusive_ns"]
            and (row["scope"] is None or re.fullmatch("[a-z][a-z0-9-]*", row["scope"])),
            "invalid profiled operation",
        )


def _validate(report):
    _require(report["schema"] == 1, "unknown report format")
    n = report["rounds"]
    _require(_integer(n) and n in range(6, 121, 6), "incorrect number of rounds")
    _require(
        _digest(report["script_sha256"]) and _digest(report["arguments_sha256"]), "script identity"
    )
    _require(isinstance(report["script"], str) and report["script"], "script name")
    previous = 0
    for item in report["input_files"]:
        _require(
            _integer(item["position"])
            and item["position"] > previous
            and _integer(item["bytes"])
            and _digest(item["sha256"]),
            "file argument",
        )
        previous = item["position"]
    scopes = report["scopes"]
    _require(
        isinstance(scopes, list)
        and scopes
        and len(set(scopes)) == len(scopes)
        and all(re.fullmatch("[a-z][a-z0-9-]*", s) for s in scopes),
        "scope names",
    )
    versions = report["versions"]
    _require(
        all(
            isinstance(versions[k], str) and versions[k]
            for k in ("python", "astropy", "numpy", "rastropy")
        ),
        "version information",
    )
    _require(_integer(report["system"]["threads"]) and report["system"]["threads"] > 0, "threads")
    result = report["observed"]
    _require(
        all(_integer(result[k]) for k in ("files", "bytes", "stdout_bytes", "stderr_bytes"))
        and (result["stdout_bytes"] or (result["files"] and result["bytes"]))
        and all(_digest(result[k]) for k in ("tree", "stdout", "stderr")),
        "output metadata",
    )
    expected = fingerprint(result)
    if "profile" in report or "profile_output" in report:
        _require(report["profile_output"] == expected, "profile output mismatch")
        _validate_profile(report["profile"], versions)
    blocks = report["visits"]
    _require(len(blocks) == n + 1, "missing round")
    for i, (order, block) in enumerate(zip((ARMS, *schedule(n)), blocks, strict=True)):
        _require(tuple(row["arm"] for row in block) == order, "incorrect arm order")
        for row in block:
            _require(row["output"] == expected, "output mismatch")
            _require(_integer(row["wall_ns"]) and row["wall_ns"] > 0, "invalid wall clock")
            _require(isinstance(row["dispatch"], list), "invalid dispatch trace")
            if i or row["arm"] != "rastropy":
                _require(not row["dispatch"], "unexpected instrumentation")
            for call in row["dispatch"]:
                _require(
                    all(isinstance(call[key], str) for key in ("operation", "backend", "reason"))
                    and _integer(call["calls"])
                    and call["calls"] > 0,
                    "invalid call count",
                )


def summarize(report):
    _validate(report)
    n = report["rounds"]
    visits = report["visits"][1:]
    times = {
        a: [next(r["wall_ns"] for r in block if r["arm"] == a) for block in visits] for a in ARMS
    }
    sample = np.random.default_rng(SEED).integers(0, n, (SAMPLES, n))

    def paired(arm):
        ratios = np.divide(times["stock"], times[arm])
        bounds = np.quantile(np.median(ratios[sample], axis=1), [0.025, 0.975])
        return [float(median(ratios)), *map(float, bounds)]

    control = paired("repeat")
    speed = paired("rastropy")
    calls = report["visits"][0][-1]["dispatch"]
    native = sum(c["calls"] for c in calls if c["backend"] == "rust")
    center, low, high = speed
    if not native:
        verdict = "No Rust dispatch observed in warmup"
    elif control[1] < 0.95 or control[2] > 1.05:
        verdict = "Speedup withheld · stock repeats varied"
    elif center > 1.05 and low > 1:
        saved = 100 * (1 - 1 / center)
        amount = ">99.9" if saved >= 99.95 else f"{saved:.1f}"
        verdict = f"{center:.2f}× faster · {amount}% less time"
    elif center < 1 / 1.05 and high < 1:
        verdict = f"{100 * (1 / center - 1):.1f}% more time with Rastropy"
    else:
        verdict = "No clear change"
    return dict(
        verdict=verdict,
        median_ns={a: median(t) for a, t in times.items()},
        stock_over_repeat=control,
        stock_over_rastropy=speed,
        rust_calls=native,
        seed=SEED,
        bootstrap_samples=SAMPLES,
    )


def _text(value):
    return escape("".join(c if c.isprintable() else "?" for c in value))


def _rows(result):
    times = result["median_ns"]
    limit = max(times.values())
    factor, unit = (1e9, "s") if limit >= 1e9 else (1e6, "ms")
    for a in ("stock", "rastropy", "repeat"):
        yield a, LABELS[a], times[a] / limit, f"{times[a] / factor:,.3f} {unit}"


def _svg(report, summary):
    rows = []
    for i, (arm, label, fraction, duration) in enumerate(_rows(summary)):
        y = 95 + 38 * i
        width = round(357 * fraction, 3)
        rows.append(f"""<g class="{arm}">
<text x="18" y="{y}">{label}</text>
<rect x="151" y="{y - 14}" width="{width}" height="15" rx="2"/>
<text x="674" y="{y}" text-anchor="end">{duration}</text>
</g>""")
    caption = _text(summary["verdict"])
    n = report["rounds"]
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="692" height="226"
 viewBox="0 0 692 226"
 font-family="Arial,sans-serif" font-size="17" role="img">
<title>Astropy and Rastropy · {caption}</title>
<desc>Median elapsed time from process launch to exit. Shorter is faster.</desc>
<style>
.bg{{fill:#f6f8fb}}.ink{{fill:#172337}}.stock{{fill:#385582}}
.rastropy{{fill:#b51b4d}}.repeat{{fill:#516179}}
@media(prefers-color-scheme:dark){{
.bg{{fill:#161e2b}}.ink{{fill:#eef3fc}}.stock{{fill:#a4caff}}
.rastropy{{fill:#ff91b6}}.repeat{{fill:#b5c3d7}}}}
</style>
<rect class="bg" width="100%" height="100%" rx="10"/>
<text class="ink" x="18" y="31" font-size="22" font-weight="bold">{caption}</text>
<text class="ink" x="18" y="58" font-size="15">Median elapsed time · shorter is faster</text>
{chr(10).join(rows)}
<text class="ink" x="18" y="207" font-size="14">
{n} paired rounds · includes startup and shutdown · output checks passed</text>
</svg>
"""


_PROFILE_STYLE = """
main{max-width:880px;padding:clamp(12px,3vw,26px);margin:0 auto}
h2,th{color:light-dark(#485e76,#b5c3d7);font-size:13px}
h2{font-weight:600;margin:0 0 6px}h1{margin:0 0 18px;font-size:clamp(20px,4vw,26px)}
section{padding:5px 0}summary{padding:6px 0}td,th{padding-block:9px}
code{display:block;border-left:3px solid var(--line);padding:6px 10px;font-size:13px}
details{margin:20px 0}table{font-size:13px}td:last-child{font-weight:600}
th:first-child{width:33%}th:nth-child(2){width:16%}
.functions th:first-child{width:48%}.functions th:nth-child(2){width:20%}
.functions td:nth-child(3),.functions th:nth-child(3){text-align:right;padding-right:14px}
@media(max-width:620px){
  .bar{grid-template-columns:96px minmax(0,1fr) 79px;font-size:12px}
  table,tbody{display:block}
  thead{position:absolute;clip-path:inset(100%);height:1px;overflow:hidden}
  tr{display:grid;grid-template-columns:1fr auto auto;gap:4px 10px;
     padding:10px 0;border-top:1px solid var(--line)}
  td,td:last-child,.functions td:nth-child(3){width:auto;border:0;padding:0}
  td:first-child{grid-column:1/-1;font-weight:600}td:last-child{white-space:nowrap}
  td:nth-child(3){grid-column:1/-1;grid-row:3}td:last-child{grid-column:3}
  td:nth-child(2){color:light-dark(#485e76,#b5c3d7)}
  .functions td:nth-child(3){grid-column:2;grid-row:2}
  .functions td:nth-child(3)::before,td:nth-child(4)::before{content:"Calls "}
  .functions td:nth-child(4)::before{content:""}
  .functions td:nth-child(4)::after{content:" ms"}
}
"""


def _profile_html(info):
    if info is None:
        return ""
    rows = "".join(
        f"<tr><td>{_text(r['operation']).replace('.', '.<wbr>')}</td>"
        f"<td>{_text(r['scope'] or '—')}</td>"
        f"<td>{r['calls']:,}</td><td>{r['inclusive_ns'] / 1e6:,.3f}</td></tr>"
        for r in info["operations"]
    )
    if not rows:
        rows = '<tr><td colspan="4">No Astropy Python calls identified</td></tr>'
    return f"""
<details open><summary>Where did the original script spend time?</summary>
<p>One unscoped profile, excluded from the benchmark. Times include subcalls and
profiler overhead. A suggested scope still needs to accept the inputs.</p>
<table class="functions"><thead><tr><th>Astropy function</th><th>Scope to try</th>
<th>Calls</th><th>Total ms</th></tr></thead><tbody>{rows}</tbody></table></details>
"""


def _html(report, summary):
    def interval(values):
        mid, a, b = values
        return f"{mid:.3f}× [{a:.3f}, {b:.3f}]"

    chart = "".join(
        f'<div class="{arm} bar"><b>{label}</b><i><span style="width:{fraction * 100:.5f}%"></span>'
        f"</i><b>{time}</b></div>"
        for arm, label, fraction, time in _rows(summary)
    )
    calls = report["visits"][0][-1]["dispatch"]
    trace = "".join(
        f"<tr><td>{_text(c['operation'])}</td><td>{_text(c['backend'])}</td>"
        f"<td>{_text(c['reason'])}</td><td>{c['calls']:,}</td></tr>"
        for c in calls
    )
    if not trace:
        trace = '<tr><td colspan="4">No dispatch records</td></tr>'
    observed = report["observed"]
    versions = " · ".join(f"{_text(k)} {_text(v)}" for k, v in sorted(report["versions"].items()))
    scopes = " ".join("--scope " + s for s in report["scopes"])
    unit = "file" if "profile" in report and observed["files"] == 1 else "files"
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Astropy vs. Rastropy · {_text(report["script"])}</title>
<style>
:root{{color-scheme:light dark;--line:var(--border,light-dark(#dae1eb,#3c4758))}}
*{{box-sizing:border-box}}
body{{margin:0;font:14px/1.5 var(--font-sans,system-ui,sans-serif);
color:var(--foreground,light-dark(#172337,#eef3fc));font-variant-numeric:tabular-nums}}
main{{max-width:800px;margin:auto;overflow-wrap:anywhere}}
h1{{font-size:22px;line-height:1.2}}h2{{font-size:16px}}
.bar{{display:grid;grid-template-columns:108px minmax(0,1fr) 110px;
gap:8px;margin:12px 0;align-items:center}}
.bar b:last-child{{text-align:right}}
i{{background:var(--line)}}i,span{{display:block;height:13px;border-radius:2px}}
span{{background:currentColor}}
.stock{{color:var(--chart-2,light-dark(#385582,#a4caff))}}
.rastropy{{color:var(--chart-1,light-dark(#b51b4d,#ff91b6))}}
.repeat,small{{color:var(--muted-foreground,light-dark(#516179,#b5c3d7))}}
section{{border-block:1px solid var(--line)}}details{{margin:14px 0}}
summary{{cursor:pointer;font-weight:600}}
table{{width:100%;border-collapse:collapse;table-layout:fixed}}
td,th{{padding:5px 5px 5px 0;border-bottom:1px solid var(--line);text-align:left}}
td:last-child,th:last-child{{width:14%;text-align:right}}
@media(max-width:530px){{.bar{{grid-template-columns:88px minmax(0,1fr) 90px;
gap:4px;font-size:12px}}table{{font-size:12px}}}}
{_PROFILE_STYLE if "profile" in report else ""}</style><main>
<h2>{_text(report["script"])} · {report["rounds"]} paired rounds</h2>
<h1>{_text(summary["verdict"])}</h1>
<section>{chart}</section>
<p>Median elapsed time from Python launch to exit. Shorter is faster.
The stock repeat runs the original script a second time.</p>
<p><b>All checked outputs matched.</b> Each run wrote {observed["files"]:,} {unit}
({observed["bytes"]:,} bytes), {observed["stdout_bytes"]:,} bytes to stdout
and {observed["stderr_bytes"]:,} bytes to stderr.</p>
<p><code>python -m rastropy {scopes}</code></p>
<details open><summary>What ran during warmup?</summary>
<table><thead><tr><th>Operation</th><th>Backend</th><th>Reason</th><th>Calls</th></tr></thead>
<tbody>{trace}</tbody></table></details>{_profile_html(report.get("profile"))}
<details><summary>Paired ratios and 95% bootstrap intervals</summary>
<p>Stock / Rastropy {interval(summary["stock_over_rastropy"])}<br>
Stock / repeat {interval(summary["stock_over_repeat"])}</p>
<p>Ratios are medians of within-round ratios. {SAMPLES:,} resamples of whole rounds.
We withhold speed claims if the repeat interval extends outside 0.95–1.05 or warmup
recorded no Rust dispatch. A gain requires a ratio above 1.05 and lower bound above 1.
A loss requires a ratio below 1/1.05 and upper bound below 1.</p></details>
<small>{versions}</small></main></html>
"""


def files(report):
    summary = summarize(report)
    data = dict(measurements=report, summary=summary, sha256=fingerprint(report))
    return {
        "report.json": (
            json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n"
        ).encode(),
        "comparison.svg": _svg(report, summary).encode(),
        "compare.html": _html(report, summary).encode(),
    }


def verify(folder):
    report = json.loads((folder / "report.json").read_bytes())["measurements"]
    for name, expected in files(report).items():
        _require((folder / name).read_bytes() == expected, "inconsistent " + name)
