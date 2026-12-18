"""The four jobs, their observers and the registered schedule."""

from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, orders, sha
from docs.benchmarks.development296.study import ARMS, SOURCES, inputs

HERE = Path(__file__).resolve().parent
CASES = {"guide": 24, "medium": 16, "large": 12, "super": 8}
SEED = 3542026
FILES = (
    *SOURCES,
    "build.rs",
    "uv.lock",
    "src/rastropy/_image_rendering.py",
    "rust/src/display.rs",
    "rust/src/short_stack_mad.rs",
    "examples/ccd_rgba.py",
    ".github/workflows/image-rendering.yml",
    *(
        f"docs/benchmarks/development354/{n}"
        for n in ("study.py", "run.py", "measure.sh", "METHOD.md")
    ),
)


def manifest():
    return {p: sha(ROOT / p) for p in FILES}


def schedule(task):
    return [list(ARMS), *orders(ARMS, CASES[task] // 4)]


def expected(task, arm):
    hits = {}
    n = len(inputs(task))
    if arm in ("previous", "current"):
        hits["visualization.AsymmetricPercentileInterval.get_limits:rust:"] = n
        if task == "guide":
            hits["photutils.datasets.make_model_image:rust:ordered Gaussian stamps"] = 2
        else:
            hits["fits.header:rust:card images"] = n
            hits["fits.scale:rust:private read"] = n
    if arm == "current":
        hits["visualization.ImageNormalize:rust:sqrt"] = 4 if task == "guide" else n
        hits["matplotlib.Colormap:rust:bytes"] = 2 if task == "guide" else n
        if task == "guide":
            hits["matplotlib.Colormap:rust:float"] = 2
    return hits
