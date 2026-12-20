"""Small accessible SVG charts for repository readers in dark or light mode."""

from html import escape

THEME = """
.bg{fill:#f7f9fc}.ink{fill:#132e43}.muted{fill:#456075}.track{fill:#dbe5ec}
.stock{fill:#255f9c}.rust{fill:#b71e4b}.hit{fill:#047363}.change{fill:#a64816}
.fill{fill:#697e94}.light{fill:#f7f9fc}
.line{stroke:#c9d7e0;stroke-width:1}.stem{stroke:#89a1b3;stroke-width:3}
.mark{fill:none;stroke:#f7f9fc;stroke-width:2}
@media(prefers-color-scheme:dark){
.bg{fill:#0f2132}.ink{fill:#f2f8ff}.muted{fill:#b5c9d9}.track{fill:#324b60}
.stock{fill:#8dc7ff}.rust{fill:#ff91af}.hit{fill:#51d4be}.change{fill:#ffb37e}
.fill{fill:#9eb3c5}.light{fill:#0f2132}
.line{stroke:#334e65}.stem{stroke:#7592ac}.mark{stroke:#0f2132}}
"""


class Figure:
    """Text remains selectable and the image has an accessible title and summary."""

    def __init__(self, width, height, title, description):
        self.width, self.height = width, height
        self.items = [
            '<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="title summary" '
            f'viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
            'font-family="system-ui, DejaVu Sans, sans-serif" '
            'style="font-variant-numeric:tabular-nums">',
            f'<title id="title">{escape(title)}</title>',
            f'<desc id="summary">{escape(description)}</desc>',
            f"<style>{THEME}</style>",
        ]
        self.bar(0, 0, width, height, "bg", radius=15)

    def text(self, x, y, value, size=16, weight=450, kind="ink", anchor="start"):
        self.items.append(
            f'<text x="{x:g}" y="{y:g}" class="{kind}" font-size="{size}" '
            f'font-weight="{weight}" text-anchor="{anchor}">{escape(str(value))}</text>'
        )

    def bar(self, x, y, width, height, kind, radius=2):
        self.items.append(
            f'<rect x="{x:g}" y="{y:g}" width="{width:g}" height="{height:g}" '
            f'rx="{radius:g}" class="{kind}"/>'
        )

    def dot(self, x, y, r, kind):
        self.items.append(f'<circle cx="{x:g}" cy="{y:g}" r="{r:g}" class="{kind}"/>')

    def line(self, x1, y1, x2, y2, kind="line"):
        self.items.append(
            f'<line x1="{x1:g}" x2="{x2:g}" y1="{y1:g}" y2="{y2:g}" class="{kind}"/>'
        )

    def svg(self):
        return "\n".join(self.items + ["</svg>", ""])
