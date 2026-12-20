"""Code shared by the FITS method explorer and the full benchmark dashboard."""

from docs.benchmarks.development374.tasks import HEADERS, TASKS

TIPS = {
    "horse": "Select the primary Horsehead image by index 0.",
    "hst_first": "Read the science plane in extension 1 of each Hubble ACS exposure.",
    "chips": "Take science extensions 1 and 4 from the same ACS/WFC file.",
    "wfc": "Read science, uncertainty and quality images from both Hubble detectors.",
    "jwst_first": "Map the science plane in each of 15 JWST NIRSpec exposures.",
    "jwst_pair": "Read the science and uncertainty images from the same 15 exposures.",
    "jwst_five": (
        "Read SCI, ERR, DQ and both variance images from the same 15 exposures. "
        "DQ needs an unsigned conversion. The direct getdata scope delegates that plane."
    ),
    "jwst_headers": "Return the 15 science images with their editable extension headers.",
    "tess_first": "Map the science array in each of ten TESS full-frame exposures.",
    "tess_headers": "Return ten TESS arrays with their editable extension headers.",
    "tess_copy": "Copy all 177.54 MB of science pixels into private arrays with memmap=False.",
    "flags": "Count pixels with bit 256 set in the two Hubble DQ images. Counts are 0 and 6,349.",
    "crop": "Write a 167,040-byte FITS cube of ten 64 × 64 windows from the TESS frames.",
    "m13": "Read and convert five M13 images to uint16 in memory.",
    "stack": "Convert and sum five M13 frames in float64 and write an 11,586,240-byte FITS file.",
}

EXPORTS = ("stack", "crop")
FUNCTIONS = dict(flags="flag_counts", crop="crop_cube", stack="sum_frames")
SCOPES = (
    ("original", ""),
    ("lazy", "fits_open"),
    ("general", "fits"),
    ("separate", ""),
    ("direct", "fits_getdata"),
)


def description(task):
    message = TIPS[task]
    if task in ("m13", "stack"):
        return message + (
            " Both specialized scopes delegate. The general FITS scope converts in Rust."
        )
    if task not in (*FUNCTIONS, "tess_copy", "jwst_five"):
        message += " Mapping can defer pixel reads."
    return message


def imports(task):
    return "from examples.fits_open_images import " + FUNCTIONS.get(task, "planes")


def operation(task, separate=False):
    args = ["paths"]
    if task in EXPORTS:
        args.append("next(outputs)")
    elif task != "flags":
        args.append(repr(TASKS[task].indices))
        if task in HEADERS:
            args.append("headers=True")
        if task == "tess_copy":
            args.append("copy=True")
    if separate:
        args.append("separate=True")
    return FUNCTIONS.get(task, "planes") + "(" + ", ".join(args) + ")"


def example(task):
    lines = ["import rastropy as rt", imports(task), ""]
    if task in EXPORTS:
        lines.extend(
            [
                "from pathlib import Path",
                "# Use a new output directory.",
                "names = ('original', 'lazy', 'general', 'separate', 'direct')",
                "files = [Path(name + '.fits') for name in names]",
                "outputs = iter(files)",
                "",
            ]
        )
    lines.append("# Use one ordered list of local paths throughout.")
    for name, scope in SCOPES:
        if name in ("original", "separate"):
            style = (
                "fits.open once per file" if name == "original" else "fits.getdata once per image"
            )
            lines.extend(["", "# " + style])
        prefix = ""
        if scope:
            lines.append("with rt.accelerate_" + scope + "():")
            prefix = "    "
        call = operation(task, name in ("separate", "direct"))
        lines.append(prefix + ("" if task in EXPORTS else name + " = ") + call)
    if task in EXPORTS:
        lines.extend(["", "assert len({f.read_bytes() for f in files}) == 1"])
    return "\n".join(lines)
