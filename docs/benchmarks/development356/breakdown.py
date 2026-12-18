"""An additive comparison of the guide on one shared seconds axis."""

from statistics import mean

ARMS = ("stock", "previous", "current")
LABELS = ("Astropy + Reproject", "Rastropy · WCS", "Rastropy · WCS + color")
PARTS = ("Coadds", "Plot exports", "Other work")


def elapsed(record):
    for arm in ARMS:
        vectors = []
        for group in record["rounds"][1:]:
            row = group["entries"][arm]
            t = row["clocks"]
            a = sum(t["stages"])
            b = sum(row["render"]["saves"].values())
            other = t["wall"] - a - b
            if min(a, b, other) <= 0:
                raise ValueError("nonpositive interval")
            vectors.append((a, b, other))
        yield [mean(v) / 1e9 for v in zip(*vectors, strict=True)]


def alt(data):
    return "Mean seconds for three coadds, plot exports and other work. " + " ".join(
        f"{label} took {sum(row):.2f} s ({row[0]:.2f}, {row[1]:.2f}, {row[2]:.2f})."
        for label, row in zip(LABELS, data, strict=True)
    )


def chart(data, mobile):
    width, margin, step = (360, 14, 90) if mobile else (900, 24, 94)
    height = 87 + 3 * step
    size = 14 if mobile else 18
    right = width - margin
    span = width - 2 * margin
    key = [margin, margin + 93, margin + 213] if mobile else [margin, margin + 164, margin + 361]
    factor = span / max(sum(row) for row in data)
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="Arial,sans-serif" role="img">',
        "<title>M17 · Time spent at each step</title>",
        f"<desc>{alt(data)}</desc>",
        """<style>
text{fill:#172337;font-variant-numeric:tabular-nums}
.bg{fill:#f6f8fb}.quiet{fill:#465870}.c0{fill:#245e9c}.c1{fill:#008679}.c2{fill:#bd7b1d}
@media(prefers-color-scheme:dark){
text{fill:#eff4fa}.bg{fill:#161e2b}.quiet{fill:#bac7dd}
.c0{fill:#89b6f6}.c1{fill:#57ccbd}.c2{fill:#ffc463}}
</style>""",
        '<rect class="bg" width="100%" height="100%" rx="12"/>',
    ]

    def text(x, y, t, bold=False, small=False, end=False):
        font = size - int(small)
        svg.append(
            f'<text x="{x}" y="{y}" font-size="{font}" '
            f'font-weight="{700 if bold else 400}" class="{"quiet" if small else ""}" '
            f'text-anchor="{"end" if end else "start"}">{t}</text>'
        )

    text(margin, 26, "M17 · Eight images on one CPU", True)
    if not mobile:
        text(right, 26, "Mean seconds per run", small=True, end=True)
    for i, name in enumerate(PARTS):
        svg.append(f'<rect x="{key[i]}" y="43" width="12" height="12" rx="2" class="c{i}"/>')
        text(key[i] + 17, 54, name, small=True)
    for j, (name, values) in enumerate(zip(LABELS, data, strict=True)):
        y = 87 + j * step
        text(margin, y, name, True)
        text(right, y, f"{sum(values):.2f} s", True, end=True)
        x = margin
        for i, value in enumerate(values):
            length = value * factor
            svg.append(
                f'<rect x="{x:.4f}" y="{y + 10}" width="{length:.4f}" height="18" class="c{i}"/>'
            )
            x += length
            svg.append(
                f'<rect x="{key[i]}" y="{y + 40}" width="10" height="10" rx="2" class="c{i}"/>'
            )
            text(key[i] + 17, y + 50, f"{value:.2f} s", small=True)
    return "\n".join([*svg, "</svg>", ""])
