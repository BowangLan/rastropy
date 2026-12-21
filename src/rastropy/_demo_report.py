"""Terminal and offline HTML views of a local, paired time-series comparison."""

from html import escape

from ._demo import ARMS, CLOCKS, COPIES, METHODS, encode, inputs, round_totals

NAMES = {"blocks": "Bayesian Blocks", "eclipse": "Box least squares"}
CALLS = {
    "blocks": (
        'bayesian_blocks(t, x, error, fitness="measures", p0=0.05)',
        "accelerate_bayesian_blocks()",
    ),
    "eclipse": (
        'model.power(periods, durations, method="fast",\n'
        '            objective="likelihood", oversample=10)',
        "accelerate_transit_search(workers=1)",
    ),
}
ARMS_SHOWN = (("Astropy", "astropy"), ("Rastropy", "rastropy"))


def format_ms(n):
    if n < 0.001:
        return f"{n * 1e6:.1f} ns"
    if n < 1:
        return f"{n * 1000:.1f} µs"
    return f"{n:.2f} ms" if n < 1000 else f"{n / 1000:.2f} s"


def gain(s):
    status = s["status"]
    if status == "noisy":
        return "Noisy repeats"
    if status == "inconclusive":
        return "Inconclusive"
    r = s["ratio"][0]
    if status == "slower":
        return f"{(1 / r - 1) * 100:.1f}% slower"
    return f"{r:.2f}× faster"


def answer(method, item):
    fit = item["answer"]
    if method == "blocks":
        return f"{len(fit['edges'])} matching boundaries"
    return (
        f"8 matching arrays · {fit['period']:.10f} days · "
        f"{len(fit['inside'])} matching in-eclipse observations"
    )


def lengths(record):
    ms = record["ms"]
    upper = max(ms[key] for _, key in ARMS_SHOWN)
    for label, key in ARMS_SHOWN:
        yield label, key, ms[key], ms[key] / upper


def console(report):
    lines = [
        "ZTF J1637+4917 · 897 measurements · median CPU time per call",
        "Both methods use the same data. Compare bar lengths within each pair.",
    ]
    for k in METHODS:
        item = report["methods"][k]
        lines.extend(["", NAMES[k] + " · " + answer(k, item)])
        if not item["summary"]:
            lines.append("  Astropy fallback. " + item["route"]["reason"])
            continue
        summary = item["summary"]["cpu"]
        for name, _, time, fraction in lengths(summary):
            bar = "█" * int(28 * fraction)
            if not bar:
                bar = "·"
            lines.append(f"  {name:<9} {bar:<28}  {format_ms(time):>11}")
        lines.append(f"  {gain(summary)} · Rust ran · {item['route']['reason']}")
    lines.extend(
        [
            "",
            "8,193 trial periods near a known eclipse. This checks a small window.",
            "A noisy repeat withholds the ratio. Each scope includes entry and exit.",
        ]
    )
    return "\n".join(lines)


def bars(clock, summary):
    lines = []
    for name, key, time, fraction in lengths(summary):
        lines.append(
            f'<div class="bar {key}"><b>{name}</b><span>'
            f'<i style="width:{100 * fraction:.9f}%"></i></span>'
            f"<strong>{format_ms(time)}</strong></div>"
        )
    note = (
        "The 95% repeat interval extended outside 0.95–1.05. Ratio withheld."
        if summary["ratio"] is None
        else "95% interval for the paired ratio "
        f"{summary['ratio'][1]:.2f}–{summary['ratio'][2]:.2f}×"
    )
    color = "ok" if summary["status"] == "faster" else "note"
    show = "" if clock == "cpu" else " hidden"
    return (
        f'<div data-clock="{clock}"{show}><div class="result {color}">{gain(summary)}</div>'
        + "".join(lines)
        + f'<p class="hint">{note}</p></div>'
    )


def table(method, item, clock):
    controls = item["summary"][clock]["controls"]
    labels = []
    for name, (_, low, high) in zip(("Astropy", "Rastropy"), controls, strict=True):
        labels.append(f"{name} {low:.4f}–{high:.4f}")
    show = "" if clock == "cpu" else " hidden"
    header = (
        "<tr><th>Round</th><th>Astropy</th><th>Repeat</th><th>Rastropy</th><th>Repeat</th></tr>"
    )
    rows = []
    copies = COPIES[method] * (len(item["visits"]) // (8 * len(ARMS)))
    for n, totals in enumerate(round_totals(item["visits"], clock), 1):
        values = {k: value / (copies * 1e6) for k, value in totals.items()}
        rows.append(
            f"<tr><th>{n}</th>" + "".join(f"<td>{values[k]:.4f}</td>" for k in ARMS) + "</tr>"
        )
    return (
        f'<div data-clock="{clock}"{show}><p>95% repeat intervals · {" · ".join(labels)}</p>'
        '<div class="scroll"><table><caption>Milliseconds per call, '
        "including the independent repeats</caption>"
        f"<thead>{header}</thead><tbody>{''.join(rows)}</tbody></table></div></div>"
    )


def panel(method, item):
    call, scope = CALLS[method]
    indent = call.replace("\n", "\n    ")
    code = escape(
        f"# Astropy\noriginal = {call}\n\n# Rastropy\nwith rt.{scope}:\n    fast = {indent}"
    )
    detail = (
        "897 measurements with their reported errors"
        if method == "blocks"
        else "8,193 trial periods · 13 durations · equal weights"
    )
    parts = [
        f'<section id="{method}"><div class="heading"><h2>{NAMES[method]}</h2><p>{detail}</p></div>'
    ]
    routed = bool(item["summary"])
    if routed:
        parts.extend(bars(k, item["summary"][k]) for k in CLOCKS)
    else:
        parts.append(
            f'<p class="warning">Astropy fallback · {escape(item["route"]["reason"])}. '
            "No comparison timed.</p>"
        )
    label = "Rust ran" if routed else "Astropy ran"
    parts.append(f'<div class="match"><strong>{label}</strong> · {answer(method, item)}</div>')
    parts.append(
        "<details><summary>"
        + ("Code and all eight rounds" if routed else "Compare calls")
        + f"</summary><pre><code>{code}</code></pre>"
    )
    if routed:
        parts.extend(table(method, item, k) for k in CLOCKS)
    return "".join(parts) + "</details></section>"


def page(report):
    t, x, _, _, _ = inputs()
    b = report["methods"]["blocks"]["answer"]
    e = report["methods"]["eclipse"]["answer"]
    p, c, d = e["period"], e["center"], e["width"]
    dt = (t - c + p / 2) % p - p / 2
    data = dict(
        time=t.tolist(),
        magnitude=(-x).tolist(),
        minutes=(1440 * dt).tolist(),
        indices=e["inside"],
        edges=b["edges"],
        duration=d * 1440,
        period=p * 1440,
    )
    system = report["machine"]
    caption = " · ".join(
        f"{label} {escape(system[k])}"
        for label, k in (
            ("Python", "python"),
            ("Astropy", "astropy"),
            ("Rastropy", "rastropy"),
            ("NumPy", "numpy"),
        )
    )
    host = escape(system["os"] + " " + system["architecture"])
    panels = "".join(panel(name, report["methods"][name]) for name in METHODS)
    status = (
        "Both comparisons matched Astropy"
        if all(row["summary"] for row in report["methods"].values())
        else "Check the execution paths below"
    )
    bottom = _BOTTOM.replace("%%DESIGN%%", _DESIGNS[report["format"]])
    return (
        _TOP.replace("%%STATUS%%", status)
        + panels
        + bottom.replace("%%RUNTIME%%", caption)
        .replace("%%HOST%%", host)
        .replace("%%NATIVE%%", escape(system["native"]))
        .replace("%%DATA%%", encode(data).decode("ascii"))
    ).encode("utf-8")


_DESIGNS = {
    1: """Both methods ran in one Python process with one untimed comparison, then eight
          balanced rounds on prepared arrays. Each round repeats both arms independently.""",
    2: """An untimed comparison checks each method. When Rust runs, eight paired
          rounds compare Astropy with Rastropy on prepared arrays in one Python process.
          Each library has a separate repeat. Each Bayesian Blocks round starts with
          two untimed calls. The four timing groups then follow each possible group once,
          including themselves. The table shows the mean per call over four pairs of calls
          for each group. The eclipse search makes one call per group per round.""",
}


_TOP = """<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width,initial-scale=1" />
    <title>Astropy vs. Rastropy · Local comparison on ZTF J1637+4917</title>
    <style>
      :root {
        color-scheme: light dark;
        --bg: #f0f4f7;
        --paper: white;
        --ink: #152b40;
        --muted: #476075;
        --rule: #d5e0e7;
        --astropy: #195e9d;
        --rastropy: #b31950;
        --positive: #06725d;
        --tint: #e8f7f1;
        --shade: #f6f9fc;
        --track: #e6eef3;
        --dot: #477090;
      }
      @media (prefers-color-scheme: dark) {
        :root {
          --bg: #0b1625;
          --paper: #132439;
          --ink: #edf6ff;
          --muted: #b0c7de;
          --rule: #30465b;
          --astropy: #80c5ff;
          --rastropy: #ff8fb0;
          --positive: #78ddbd;
          --tint: #123b38;
          --shade: #0e1f30;
          --track: #263e55;
          --dot: #8bbbd5;
        }
      }
      * {
        box-sizing: border-box;
      }
      body {
        margin: 0;
        background: var(--bg);
        color: var(--ink);
        font:
          15px/1.45 system-ui,
          sans-serif;
        font-variant-numeric: tabular-nums;
      }
      main {
        max-width: 910px;
        padding: 26px 20px;
        margin: auto;
      }
      h1,
      h2,
      h3,
      p {
        margin: 0;
      }
      h1 {
        font-size: clamp(26px, 5vw, 37px);
        letter-spacing: -0.045em;
        margin: 4px 0;
      }
      h2 {
        font-size: 21px;
        letter-spacing: -0.025em;
      }
      p,
      footer,
      .hint {
        color: var(--muted);
      }
      .kicker {
        font-size: 13px;
        color: var(--positive);
        font-weight: 750;
        letter-spacing: 0.06em;
      }
      header,
      .layout {
        display: flex;
        align-items: center;
        gap: 12px;
        justify-content: space-between;
        flex-wrap: wrap;
      }
      header {
        margin-bottom: 20px;
      }
      nav {
        padding: 3px;
        border: 1px solid var(--rule);
        background: var(--paper);
        display: flex;
        border-radius: 9px;
        max-width: 100%;
      }
      button {
        font: inherit;
        font-weight: 650;
        font-size: 14px;
        color: var(--muted);
        border: none;
        background: none;
        padding: 7px 13px;
        border-radius: 6px;
        cursor: pointer;
      }
      button[aria-pressed="true"] {
        background: var(--ink);
        color: var(--paper);
      }
      button:focus-visible,
      summary:focus-visible,
      a:focus-visible {
        outline: 3px solid var(--astropy);
        outline-offset: 2px;
      }
      section {
        position: relative;
        border: 1px solid var(--rule);
        background: var(--paper);
        border-radius: 14px;
        padding: 20px 24px 14px;
        margin: 14px 0;
      }
      .bar {
        display: grid;
        grid-template-columns: 92px minmax(0, 1fr) 105px;
        align-items: center;
        gap: 14px;
        line-height: 1.8;
        font-size: 16px;
      }
      .bar strong {
        text-align: right;
        font-weight: 650;
        color: var(--ink);
      }
      .astropy {
        color: var(--astropy);
      }
      .rastropy {
        color: var(--rastropy);
      }
      .bar span {
        background: var(--track);
        border-radius: 3px;
        overflow: hidden;
      }
      .bar i {
        display: block;
        background: currentColor;
        height: 13px;
      }
      .heading {
        padding-right: 220px;
        margin-bottom: 12px;
      }
      .heading p,
      .hint,
      footer,
      details {
        font-size: 14px;
      }
      .result {
        position: absolute;
        top: 20px;
        right: 24px;
        font-size: 22px;
        font-weight: 750;
        letter-spacing: -0.03em;
      }
      .ok {
        color: var(--positive);
      }
      .note {
        color: var(--muted);
      }
      .hint {
        text-align: right;
        margin: 6px 0 12px;
      }
      .match {
        color: var(--muted);
        background: var(--shade);
        padding: 9px 12px;
        border-radius: 6px;
        margin: 8px 0 2px;
        font-size: 14px;
      }
      .match strong {
        color: var(--ink);
      }
      details {
        margin: 6px 0 0;
      }
      summary {
        font-weight: 650;
        color: var(--astropy);
        cursor: pointer;
        padding: 6px 0;
      }
      pre,
      .scroll {
        overflow: auto;
      }
      pre {
        background: var(--shade);
        border-radius: 8px;
        padding: 12px;
        font-size: 13px;
      }
      table {
        border-collapse: collapse;
        text-align: right;
        width: 100%;
        white-space: nowrap;
      }
      td,
      th {
        padding: 5px;
        border-top: 1px solid var(--rule);
      }
      caption {
        text-align: left;
        color: var(--muted);
        padding: 8px 0;
      }
      .warning {
        color: var(--rastropy);
        margin: 12px 0;
      }
      aside {
        font-size: 14px;
      }
      figure {
        margin: 16px 0 6px;
      }
      svg {
        display: block;
        width: 100%;
        height: 223px;
        overflow: hidden;
      }
      svg text {
        fill: var(--muted);
        font:
          12px system-ui,
          sans-serif;
      }
      #caption {
        min-height: 42px;
      }
      footer {
        margin: 18px 2px;
        overflow-wrap: anywhere;
      }
      footer p {
        margin: 8px 0;
      }
      a {
        color: var(--astropy);
      }
      [hidden] {
        display: none !important;
      }
      @media (max-width: 630px) {
        main {
          padding: 17px 12px;
        }
        section {
          padding: 15px 14px 11px;
        }
        .heading {
          padding-right: 0;
          margin-bottom: 6px;
        }
        h2 {
          font-size: 19px;
        }
        .bar {
          font-size: 14px;
          grid-template-columns: 76px minmax(0, 1fr) 88px;
          gap: 7px;
        }
        .bar i {
          height: 10px;
        }
        .result {
          position: static;
          font-size: 20px;
          margin-bottom: 6px;
        }
        .hint {
          text-align: left;
          font-size: 13px;
        }
        .match {
          font-size: 13px;
        }
        button {
          font-size: 13px;
          padding: 8px 10px;
        }
      }
    </style>
  </head>
  <body>
    <main>
      <header>
        <div>
          <div class="kicker">LOCAL TEST · ZTF J1637+4917</div>
          <h1>Astropy vs. Rastropy</h1>
          <p>%%STATUS%%</p>
        </div>
        <nav aria-label="Time measurement">
          <button type="button" data-set="cpu" aria-pressed="true">CPU time</button
          ><button type="button" data-set="wall" aria-pressed="false">Elapsed</button>
        </nav>
      </header>
      <aside>
        Each pair shows the median time per call. Shorter bars are faster. Compare bars
        within a pair.
      </aside>
      <noscript
        >CPU times are shown. Enable JavaScript for elapsed times and the light
        curve.</noscript
      >
"""


_BOTTOM = """<section>
        <div class="layout">
          <h2>The 897 observations</h2>
          <nav aria-label="Light curve view">
            <button type="button" data-view="eclipse" aria-pressed="true">Eclipse</button
            ><button type="button" data-view="orbit" aria-pressed="false">Orbit</button
            ><button type="button" data-view="dates" aria-pressed="false">Dates</button>
          </nav>
        </div>
        <figure>
          <p class="hint" style="text-align: left">
            Aligned magnitude · brighter toward the top
          </p>
          <svg role="img" aria-labelledby="caption"></svg>
          <figcaption id="caption" aria-live="polite"></figcaption>
        </figure>
        <p class="hint" style="text-align: left">
          The period search covers a small window centered on the published frequency. It
          tests agreement on a known binary. It cannot measure blind recovery.
        </p>
      </section>
      <details>
        <summary>How to read these numbers</summary>
        <p>
          %%DESIGN%%
          Times include entering and leaving each scope and recording the execution path.
          Checks and chart creation are outside the clock. No timing is shown for fallback
          calls.
        </p>
        <p>
          Ratios are medians of paired ratios. Intervals use 10,000 matched resamples of the
          rounds. If either repeat interval crosses the 0.95–1.05 limits, the speed ratio is
          withheld. This short run describes one installation.
        </p>
      </details>
      <footer>
        <p>%%RUNTIME%% · %%HOST%%</p>
        <details>
          <summary>Native library SHA-256</summary>
          %%NATIVE%%
        </details>
        <p>
          Public ZTF observations from the Samuel Oschin Telescope at Palomar, via NASA/IPAC
          IRSA.
          <a
            href="https://github.com/BowangLan/rastropy/tree/main/docs/benchmarks/keller_sample"
            >Source data and credits</a
          >
          · <a href="https://arxiv.org/abs/2105.14028">Keller et al.</a>
        </p>
      </footer>
    </main>
    <script type="application/json" id="records">
      %%DATA%%
    </script>
    <script>
      "use strict";
      const all = (selector) => Array.from(document.querySelectorAll(selector));
      for (const b of all("[data-set]"))
        b.onclick = () => {
          for (const q of all("[data-set]"))
            q.setAttribute("aria-pressed", String(q === b));
          for (const el of all("[data-clock]"))
            el.hidden = el.dataset.clock !== b.dataset.set;
        };
      const r = JSON.parse(document.querySelector("#records").textContent);
      const chart = document.querySelector("svg"),
        inside = new Set(r.indices);
      let view = "eclipse";
      function draw() {
        const dates = view === "dates",
          zoom = view === "eclipse";
        const w = chart.clientWidth,
          h = chart.clientHeight;
        if (w < 110) return;
        chart.replaceChildren();
        const pad = 38,
          end = w - 14,
          bottom = h - 44;
        const span = zoom ? 3 : r.period / 2,
          lo = dates ? 0 : -span,
          hi = dates ? 610 : span;
        const x = (u) => pad + ((u - lo) * (end - pad)) / (hi - lo),
          y = (m) => 12 + ((m - 19.15) * (bottom - 12)) / 1.05;
        function mark(tag, attrs, label) {
          const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
          for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
          if (label !== undefined) el.textContent = label;
          chart.append(el);
        }
        if (dates) {
          r.edges
            .slice(1, -1)
            .forEach((t) =>
              mark("line", {
                x1: x(t),
                x2: x(t),
                y1: 8,
                y2: bottom,
                stroke: "var(--rastropy)",
                "stroke-opacity": 0.45,
              }),
            );
        } else
          mark("rect", {
            x: x(-r.duration / 2),
            y: 8,
            width: x(r.duration / 2) - x(-r.duration / 2),
            height: bottom - 8,
            fill: "var(--rastropy)",
            opacity: 0.13,
          });
        for (const m of [19.2, 19.5, 19.8, 20.1]) {
          mark("line", { x1: pad, x2: end, y1: y(m), y2: y(m), stroke: "var(--rule)" });
          mark("text", { x: pad - 7, y: y(m) + 4, "text-anchor": "end" }, m.toFixed(1));
        }
        for (const t of dates
          ? [0, 150, 300, 450, 600]
          : zoom
            ? [-3, -2, -1, 0, 1, 2, 3]
            : [-30, -15, 0, 15, 30]) {
          mark("text", { x: x(t), y: bottom + 16, "text-anchor": "middle" }, t);
        }
        mark(
          "text",
          { x: (pad + end) / 2, y: h - 4, "text-anchor": "middle" },
          dates ? "Days since first HJD" : "Minutes from eclipse center",
        );
        let shown = 0;
        const ids = r.time
          .map((_, i) => i)
          .sort((a, b) => Number(inside.has(a)) - Number(inside.has(b)));
        for (const i of ids) {
          const offset = dates ? r.time[i] : r.minutes[i],
            special = !dates && inside.has(i);
          if (offset < lo || offset > hi) continue;
          shown++;
          mark("circle", {
            cx: x(offset),
            cy: y(r.magnitude[i]),
            r: special ? 3.4 : zoom ? 2.75 : 1.95,
            fill: special ? "var(--rastropy)" : "var(--dot)",
            opacity: special ? 1 : zoom ? 0.82 : 0.45,
          });
        }
        document.querySelector("#caption").textContent = dates
          ? "The vertical lines mark " +
            (r.edges.length - 2) +
            " interior Bayesian Blocks boundaries. Some dates overlap at this scale."
          : "Showing " +
            shown +
            " measurements folded at " +
            r.period.toFixed(4) +
            " minutes. The shaded interval contains the same " +
            inside.size +
            " observations in both calls.";
      }
      for (const b of all("[data-view]"))
        b.onclick = () => {
          view = b.dataset.view;
          for (const q of all("[data-view]"))
            q.setAttribute("aria-pressed", String(q === b));
          draw();
        };
      window.addEventListener("resize", draw);
      draw();
    </script>
  </body>
</html>
"""
