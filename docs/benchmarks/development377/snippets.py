"""Run each version separately so very large catalogs can be released between reads."""

from docs.benchmarks.development377.tasks import CATALOGS

PAIRS = {
    "main": ("stock", "current"),
    "prior": ("stock", "prior"),
    "change": ("prior", "current"),
    "all": ("stock", "prior", "current"),
}
NAMES = {"stock": "original", "prior": "default", "current": "accelerated"}
CONTEXT = {"prior": "accelerate_fits_tables()", "current": "accelerate_fits_tables(masks=True)"}


def setup(clock):
    lines = ["from astropy.table import Table", "import rastropy"]
    if clock == "map":
        lines.append("from examples.catalog_counts import write_map")
    return "\n".join(lines)


def read_call(tier):
    hdu = CATALOGS[tier].hdu
    return "Table.read(path)" if hdu is None else f"Table.read(path, hdu={hdu!r})"


def action(tier, clock, mode):
    case = CATALOGS[tier]
    var = NAMES[mode]
    prefix = "" if mode == "stock" else "with rastropy." + CONTEXT[mode] + ":\n    "
    lines = [f"{prefix}{var} = {read_call(tier)}"]
    if clock == "map":
        pos = "" if case.ra == "RA" else f", {case.ra!r}, {case.dec!r}"
        lines.append(f"count = write_map({var}, '{var}.fits'{pos})")
    return "\n".join(lines)


def example(tier, clock="read", view="main"):
    pieces = [setup(clock)]
    modes = PAIRS[view]
    for i, mode in enumerate(modes):
        body = action(tier, clock, mode)
        if i + 1 < len(modes):
            body += f"\n# Use the result, then free the table.\ndel {NAMES[mode]}"
        pieces.append(body)
    return "\n\n".join(pieces)


def detail(tier):
    if tier == "fibers":
        return "Both scopes delegate this table of fewer than 4,096 rows."
    if tier in ("standard", "medium"):
        return (
            "The default scope checks for a complete table. The masks option supplies "
            "numeric masks even when all values are present."
        )
    if tier in ("large", "super", "legacy"):
        return (
            "The default scope delegates. Rust detects NaNs in numeric fields with masks=True. "
            "Astropy still creates the missing-value columns and checks text."
        )
    return (
        "The default scope delegates. With masks=True, Rust supplies the numeric masks. "
        "Astropy still processes other field types."
    )
