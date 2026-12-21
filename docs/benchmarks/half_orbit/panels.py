"""Show which sources explain changes, with the same observations behind both panels."""

from docs.benchmarks.bls_objective import binaries, fold
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import digest
from docs.benchmarks.figures import Figure
from docs.benchmarks.half_orbit import known as k
from docs.benchmarks.half_orbit import study as s

SETTINGS = (k.PRIMARY, "weighted_snr", "likelihood", "snr")
TITLES = dict(zip(k.KEYS, k.forecast.LABELS, strict=True))
TAGS = ("before", "during")
LABELS = ("After the fit", "During the fit")
PRIMARY = "accepted_direct"
MEASURES = {
    PRIMARY: "Accepted first matches",
    "accepted": "Candidates to review",
    "direct": "First matches before cuts",
    "any_equal": "Any tied maximum matches",
    "after_screen": "Matches after all cuts",
    "supported": "Later phase test passed",
}


def summary(rows, *, mobile=False):
    """The two charts share a linear 0–15 scale and the same four settings."""
    statistics = k.metrics(rows)
    blocks = tuple(MEASURES)[:2]
    w = 422 if mobile else 996
    pad = 18 if mobile else 26
    span = 286 if mobile else 318
    title = "When to limit eclipse duration"
    details = []
    for key in SETTINGS:
        for metric in blocks:
            data = statistics[key]["primary"][metric]
            a, b = (data[t] for t in TAGS)
            require(data["n"] == 15 and 0 <= a <= 15 and 0 <= b <= 15, "primary systems")
            details.append(f"{TITLES[key]}, {MEASURES[metric].lower()}, {a} to {b}.")
    alt = "Cut after the fit versus a limit during the fit on 15 binaries. " + " ".join(details)
    bottom = 681 if mobile else 451
    f = Figure(w, bottom, title, alt)
    f.text(pad, 37 if mobile else 45, title, 21 if mobile else 30, 740)
    f.text(
        pad,
        63 if mobile else 77,
        "15 known binaries  ·  Same periods and data",
        15 if mobile else 18,
        530,
        "muted",
    )
    for j, name in enumerate(LABELS):
        x = pad + j * (165 if mobile else 192)
        y = 89 if mobile else 108
        color = ("hit", "change")[j]
        f.bar(x, y - 8, 25, 9, color, 2)
        f.text(x + 34, y, name, 15 if mobile else 17, 670, color)
    for b, metric in enumerate(blocks):
        top = 130 + 254 * b if mobile else 155
        left = 151 if mobile else 242 + b * 373
        if mobile:
            f.line(pad, top - 24, w - pad, top - 24)
        f.text(pad if mobile else left, top, MEASURES[metric], 17 if mobile else 19, 710)
        for i, key in enumerate(SETTINGS):
            y = top + 36 + i * (48 if mobile else 56)
            if b == 0 or mobile:
                if mobile:
                    weight, score = TITLES[key].split(" ", 1)
                    f.text(pad, y - 4, weight, 15, 630)
                    f.text(pad, y + 13, score, 14, 510, "muted")
                else:
                    f.text(pad, y + 5, TITLES[key], 17, 560)
            extent = 211 if mobile else span - 26
            for j, name in enumerate(TAGS):
                count = statistics[key]["primary"][metric][name]
                color = ("hit", "change")[j]
                track = y + j * 21 - 16
                f.bar(left, track, extent, 11, "track")
                if count:
                    f.bar(left, track, extent * count / 15, 11, color)
                f.text(left + extent + 32, track + 11, str(count), 15, 710, color, "end")
    note = "Weighted fits use reported errors."
    if mobile:
        f.text(pad, bottom - 61, "Each full bar represents all 15 systems.", 15, 560)
        f.text(pad, bottom - 37, "Both libraries return the same answers.", 15, 530, "muted")
        f.text(pad, bottom - 16, note, 15, 530, "muted")
    else:
        f.line(pad, bottom - 76, w - pad, bottom - 76)
        f.text(pad, bottom - 46, "Each full bar represents all 15 systems. " + note, 17, 570)
        f.text(
            pad,
            bottom - 19,
            "Both libraries return the same answers. First matches are within one frequency step.",
            16,
            460,
            "muted",
        )
    return f.svg().encode()


def panel(pair, dates, later):
    """The source order and cached mask bits are identical across panels."""
    t, mag = dates
    fits = []
    for item in pair:
        if later:
            require(item["time"] == digest(t) and item["magnitude"] == digest(mag), "later data")
        for key in SETTINGS:
            row = item["fits"][key]
            basic = {
                q: row[q]
                for q in (
                    "days",
                    "duration",
                    "center",
                    "maxima",
                    "direct",
                    "steps",
                    "closest_steps",
                    "rejected",
                )
            }
            p = row["phase"]
            fits.append(
                dict(
                    **basic,
                    hit=row["direct"] and row["post"],
                    mask=p["mask"] if later else row["mask"],
                    in_transit=p["inside"] if later else row["in_transit"],
                )
            )
    require(len(fits) == 8, "four pairs")
    return dict(n=len(t), fits=fits, curve=fold.pack((t, -mag, None), fits))


def pair_data(initial, limited, rows, groups):
    lookup = {(r["index"], r["setting"]): r for r in rows}
    require(len(lookup) == len(rows) == 132, "one record per system and setting")
    stars = []
    for i, pair in enumerate(zip(initial, limited, strict=True)):
        a, b = pair
        name = a["name"]
        require(name == b["name"] and i == a["index"] == b["index"], "system order")
        t0, mag0, t, mag = k.forecast.dates(*(g[name] for g in groups))
        results = []
        for key in SETTINGS:
            result = lookup[i, key]
            require(name == result["name"], "same catalog")
            metrics = []
            for item, tag in zip(pair, TAGS, strict=True):
                fit = item["fits"][key]
                p = fit["phase"]
                metrics.append(
                    dict(
                        contrast=p["contrast"],
                        tail=p["tail"],
                        minimum=fit["limit"]["floor"],
                        possible=fit["limit"]["possible"],
                        passed=p["supported"],
                        inside=p["inside"],
                        direct=fit["direct"],
                        post=fit["post"],
                        values={metric: result[tag][metric] for metric in MEASURES},
                    )
                )
            results.append(dict(metrics=metrics, changed=result["window_changed"]))
        stars.append(
            dict(
                name=name,
                period=a["period"],
                primary=a["primary"],
                pre=a["pre"],
                results=results,
                discovery=panel(pair, (t0, mag0), False),
                later=panel(pair, (t, mag), True),
            )
        )
    return dict(
        stars=stars,
        labels=LABELS,
        metrics=MEASURES,
        settings=[TITLES[key] for key in SETTINGS],
        first=PRIMARY,
        indices=[[i, i + len(SETTINGS)] for i in range(len(SETTINGS))],
    )


def explorer(initial, limited, rows, groups):
    return binaries.view(
        pair_data(initial, limited, rows, groups), file=s.HERE / "explorer.html"
    ).encode()
