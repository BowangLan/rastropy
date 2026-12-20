"""Code shared by the ZScale charts and the benchmark explorer."""

from docs.benchmarks.development375.tasks import SHEETS, TASKS


def description(tier):
    spec = TASKS[tier]
    group = SHEETS.get(tier, tier)
    details = {
        "horse": "Use the signed 16-bit primary image.",
        "vv124": "Use the 8.59 million unsigned detector pixels of VV124 in the i band.",
        "flat3": "Use a common range for three 70-second flats in the g band.",
        "dark3": "Use a common range for three 300-second dark exposures.",
        "bias6": "Keep gray levels comparable across six bias exposures.",
        "each6": "Show local structure by fitting each of the six exposures separately.",
        "all24": "Stress test only. One range across different exposure types can hide detail.",
        "each24": "Fit each bias, dark, flat or science frame independently.",
        "hst": "Read extension 1 of the NGC104-WFC field without a mask.",
        "hst_masked": "Mask 481,126 pixels with nonzero quality flags from extension 3.",
        "tess": "Read the first sector 1 exposure in this set.",
        "tess_cube": "Use the same limits across ten consecutive full-frame images.",
    }[group]
    if tier in SHEETS:
        return details + " Supply paths in file order and choose two unused output names."
    if len(spec.paths) > 1:
        return details + " Use a C-contiguous cube ordered by frame, row and column."
    return details + (" Use a NumPy masked array." if spec.dq else " Use a C-contiguous image.")


def setup(tier):
    if tier in SHEETS:
        return (
            "import rastropy\nfrom examples.zscale_sheet import sheet\n"
            'outputs = iter(["original.png", "accelerated.png"])'
        )
    return "import rastropy\nfrom astropy.visualization import ZScaleInterval"


def operation(tier):
    spec = TASKS[tier]
    arg = "" if spec.contrast == 0.25 else f"contrast={spec.contrast}"
    if tier in SHEETS:
        extra = ", per_frame=True" if spec.each else ""
        if spec.ext:
            extra += f", ext={spec.ext}"
        if arg:
            extra += ", " + arg
        return f"sheet(paths, next(outputs){extra})"
    if spec.each:
        return f"[ZScaleInterval({arg}).get_limits(frame) for frame in cube]"
    name = "image" if len(spec.paths) == 1 else "cube"
    return f"ZScaleInterval({arg}).get_limits({name})"


def example(tier):
    call = operation(tier)
    grouping = "rastropy.accelerate_fits(), " if tier in SHEETS else ""
    return (
        f"{setup(tier)}\n\noriginal = {call}\n"
        f"with {grouping}rastropy.accelerate_image_limits():\n    accelerated = {call}"
    )
