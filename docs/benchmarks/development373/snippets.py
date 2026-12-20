"""Generate the exact getdata options and example calls for both comparison pages."""

from docs.benchmarks.development373.tasks import options

FUNCTION = dict(chips="science_chips", flags="flag_counts", crop="crop_cube", stack="add_frames")
HELP = {
    "horse": "One primary image from the Horsehead Nebula tutorial.",
    "hst": "An empty primary makes the default call check all HDUs in both Hubble ACS files.",
    "hst_first": "Read the same Hubble science arrays by selecting the first extension directly.",
    "chips": "Two fresh calls select extensions 1 and 4 in a single ACS/WFC exposure.",
    "jwst": "The default call checks every HDU in each JWST NIRSpec exposure.",
    "jwst_first": "Select the first extension of each JWST NIRSpec exposure directly.",
    "jwst_headers": "Return the JWST arrays and 15 independent, editable Astropy headers.",
    "tess": "The default call checks every HDU before returning the TESS images.",
    "tess_first": "Map ten TESS science arrays. Reading the pixels can wait until later.",
    "tess_headers": "Map the TESS frames and return an editable header with each array.",
    "tess_copy": "Read all 177.54 MB of TESS science pixels into private arrays.",
    "flags": "Read both Hubble quality planes. Bit 256 is set in 0 and 6,349 pixels.",
    "crop": "Read a 64 × 64 window per frame. Write the ten cutouts into a 167,040-byte FITS cube.",
    "m13": "Decode five unsigned primary images using the offset stored in the FITS header.",
    "stack": "Sum all five M13 images in order and write a new 11,586,240-byte FITS image.",
}


def description(task):
    if task in ("stack", "m13"):
        return (
            HELP[task] + " Only the general FITS scope accelerates the unsigned"
            " conversion. The image scope delegates these reads to Astropy."
        )
    if task not in ("flags", "crop", "tess_copy"):
        return HELP[task] + " Timing ends when the mapped arrays return."
    return HELP[task]


def operation(task):
    if task == "chips":
        return "science_chips(paths[0])"
    if task in ("crop", "stack"):
        return FUNCTION[task] + "(paths, next(outputs))"
    if task == "flags":
        return "flag_counts(paths)"
    kw = "".join(f", {k}={v!r}" for k, v in options(task).items())
    return f"[fits.getdata(path{kw}) for path in paths]"


def imports(task):
    if task in FUNCTION:
        return f"from examples.fits_image_reads import {FUNCTION[task]}"
    return "from astropy.io import fits"


def example(task):
    call = operation(task)
    lines = ["import rastropy as rt", imports(task)]
    export = task in ("crop", "stack")
    if export:
        lines.extend(
            [
                "from pathlib import Path",
                "",
                "# Choose three new output paths in an empty directory.",
                'files = [Path(n) for n in ("stock.fits", "general.fits", "image.fits")]',
                "outputs = iter(files)",
            ]
        )
    lines.extend(["", "# Use the same ordered list of local paths in all three calls."])
    for label, scope in (("stock", None), ("general", "fits"), ("image", "fits_getdata")):
        if scope:
            lines.append(f"with rt.accelerate_{scope}():")
        prefix = "    " if scope else ""
        lines.append(prefix + ("" if export else f"{label} = ") + call)
    if export:
        lines.extend(["", "assert len({p.read_bytes() for p in files}) == 1"])
    return "\n".join(lines)
