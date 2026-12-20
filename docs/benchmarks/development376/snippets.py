"""Shared chart and dashboard examples. Use the ordered paths from each task."""

from docs.benchmarks.development376.tasks import HEADERS, JWST, PRIVATE, TASKS, options

OPERATIONS = {
    "flags": ("unsigned_fits", "quality_counts", "paths"),
    "qc24": ("unsigned_fits", "levels", "paths"),
    "stack": ("fits_image_reads", "add_frames", "paths, next(outputs)"),
    "mean6": ("unsigned_fits", "mean_bias", "paths, next(outputs)"),
    "jwst_five": ("fits_open_images", "planes", "paths, (1, 2, 3, 4, 5), separate=True"),
}


def description(tier):
    if tier in OPERATIONS:
        return {
            "flags": "Count DO_NOT_USE pixels in each DQ plane, including flag combinations.",
            "jwst_five": (
                "Read SCI, ERR, DQ and two variance planes per exposure. Four can stay "
                "mapped. Only DQ needs unsigned conversion."
            ),
            "stack": "Read five aligned M13 frames, sum in float64 and write a new FITS file.",
            "mean6": "Average six biases in float64 and save the result. No clipping or trimming.",
            "qc24": "Read one frame at a time and report its minimum, maximum and mean.",
        }[tier]
    source = (
        "Read each uint32 DQ extension."
        if TASKS[tier].paths == JWST
        else "Read the uint16 primary pixels."
    )
    if tier in HEADERS:
        return source + " Include an editable Header with the original cards."
    if tier in PRIVATE:
        return source + " Disable mapping so the decoder can reuse a private read buffer."
    return source + " Both methods return a writable array with its own pixels."


PAIRS = {
    "main": ("stock", "current"),
    "prior": ("prior", "current"),
    "plain": ("plain", "current"),
    "all": ("stock", "prior", "plain", "current"),
}
NAMES = dict(stock="original", prior="general", plain="default", current="accelerated")
CONTEXT = dict(
    prior="accelerate_fits()",
    plain="accelerate_fits_getdata()",
    current="accelerate_fits_getdata(unsigned=True)",
)


def setup(tier, view="main"):
    lines = ["import rastropy"]
    if tier in OPERATIONS:
        module, fn, _ = OPERATIONS[tier]
        lines.append(f"from examples.{module} import {fn}")
    else:
        lines.append("from astropy.io import fits")
    if tier in ("mean6", "stack"):
        files = ", ".join(f'"{NAMES[k]}.fits"' for k in PAIRS[view])
        lines.append(f"outputs = iter([{files}])")
    return "\n".join(lines)


def operation(tier):
    if tier in OPERATIONS:
        _, fn, args = OPERATIONS[tier]
        return f"{fn}({args})"
    kw = "".join(f", {k}={v!r}" for k, v in options(tier).items())
    return f"[fits.getdata(p{kw}) for p in paths]"


def example(tier, view="main"):
    call = operation(tier)
    lines = [setup(tier, view), ""]
    for mode in PAIRS[view]:
        prefix = "" if mode == "stock" else f"with rastropy.{CONTEXT[mode]}:\n    "
        lines.append(f"{prefix}{NAMES[mode]} = {call}")
    return "\n".join(lines)
