"""Answer the scheduling question separately from the two equal-work comparisons."""

from docs.benchmarks.eclipse_budget.analysis import MINUTE, STRATEGIES
from docs.benchmarks.figures import Figure
from docs.benchmarks.keller_sample.graphic import display


def headline(budget):
    a = budget["saving"][0] / 60
    return {
        "Fits": f"{a:.1f} min left",
        "Exceeds": f"{-a:.1f} min over",
        "Inconclusive": f"{abs(a):.1f} min {'left' if a >= 0 else 'over'} · uncertain",
        "Withheld": "Unstable repeats",
    }[budget["decision"]]


def chart(result, *, mobile=False):
    w, h = (390, 804) if mobile else (960, 534)
    start = 18 if mobile else 32
    end = w - start
    cpu = result["cpu"]
    times = {k: d["work"] / MINUTE for k, d in cpu["sums"].items()}
    counts = result["counts"]
    summary = []
    for key in STRATEGIES:
        n, leads = counts[key]["searched"], counts[key]["leads"]
        summary.append(
            f"Searching {n} stars took Astropy {times['stock_' + key]:.2f} CPU minutes "
            f"and Rastropy {times['rust_' + key]:.2f}. "
            f"Both returned {leads} {'lead' if leads == 1 else 'leads'}."
        )
    fig = Figure(w, h, "Search time and follow-up on 64 ZTF stars", " ".join(summary))

    def bar(x, right, y, arm, label, maximum, long=False):
        tone = "stock" if arm.startswith("stock") else "rust"
        size = 16 if mobile or not long else 18
        fig.text(x, y, label, size, 650, tone)
        fig.text(right, y, f"{times[arm]:.2f} min", size, 700, "ink", "end")
        dx = (0 if mobile else 219) if long else 0
        pos = y - 18 if dx else y + 9
        length = right - x - dx - (137 if dx else 0)
        height = 23 if dx else 15
        fig.bar(x + dx, pos, length, height, "track", 4)
        fig.bar(x + dx, pos, length * times[arm] / maximum, height, tone, 4)

    fig.text(
        start,
        35 if mobile else 43,
        "Can we search all 64?" if mobile else "Can the time spent on seven stars cover all 64?",
        23 if mobile else 26,
        725,
    )
    fig.text(
        start,
        61 if mobile else 73,
        "CPU minutes · shorter is faster"
        if mobile
        else "CSV input to candidate list · one CPU · both period grids per star",
        15 if mobile else 17,
        470,
        "muted",
    )
    top = max(times["stock_screen"], times["rust_all"])
    bar(start, end, 95 if mobile else 117, "stock_screen", "Astropy · 7 stars", top, True)
    bar(start, end, 151 if mobile else 158, "rust_all", "Rastropy · 64 stars", top, True)
    budget = cpu["budget"]
    _, lo, hi = budget["saving"]
    fig.text(start, 215 if mobile else 205, headline(budget), 19, 720, "ink")
    fig.text(
        start if mobile else end,
        240 if mobile else 205,
        f"95% interval for time left{' ' if mobile else '   '}{lo / 60:+.1f} to {hi / 60:+.1f} min",
        14 if mobile else 16,
        480,
        "muted",
        "start" if mobile else "end",
    )
    y = 261 if mobile else 230
    fig.line(start, y, end, y)
    fig.text(
        start,
        y + 37,
        "How fast for the same stars?",
        20 if mobile else 22,
        715,
    )
    fig.text(
        start if mobile else end,
        y + (62 if mobile else 37),
        "Each pair has its own time scale.",
        15 if mobile else 16,
        500,
        "muted",
        "start" if mobile else "end",
    )
    for j, key in enumerate(STRATEGIES):
        x = start if mobile or not j else w // 2 + 24
        stop = end if mobile or j else w // 2 - 24
        y = 366 + j * 203 if mobile else 315
        n = counts[key]["searched"]
        text = "After cuts · 7 stars" if j == 0 else "All 64 stars"
        fig.text(x, y, text, 16 if mobile else 18, 700)
        score = cpu["policies"][key]
        tone = "rust" if score["decision"] == "Faster" else "muted"
        fig.text(stop, y, display(score), 16 if mobile else 17, 700, tone, "end")
        maximum = max(times["stock_" + key], times["rust_" + key])
        bar(x, stop, y + 36, "stock_" + key, "Astropy", maximum)
        bar(x, stop, y + 90, "rust_" + key, "Rastropy", maximum)
        n_leads = counts[key]["leads"]
        label = "lead" if n_leads == 1 else "leads"
        fig.text(
            x,
            y + 157,
            f"Both flagged {n_leads} {label} among {n} stars.",
            15 if mobile else 16,
            560,
        )
    support = sum(row["supported"] for row in result["follow_up"].values())
    conclusion = f"Later phase test · {support} of {len(result['follow_up'])} passed."
    fig.text(
        start,
        h - 25,
        conclusion if mobile else "Both read the same 23,462 observations. " + conclusion,
        15 if mobile else 16,
        470,
        "muted",
    )
    return fig.svg()
