"""Exact public operations, task sizes and batching for the image study."""

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development373.inputs import COUNTS

# Group, description, complete invocations per worker visit.
TASKS = {
    "horse": ("horse", "Horsehead · primary image", 3),
    "hst": ("hst", "Hubble · default", 2),
    "hst_first": ("hst", "Hubble · ext=1", 2),
    "chips": ("chips", "ACS/WFC · both chips", 2),
    "jwst": ("jwst", "JWST · default", 1),
    "jwst_first": ("jwst", "JWST · ext=1", 1),
    "jwst_headers": ("jwst", "JWST · image and header", 1),
    "tess": ("tess", "TESS · default", 1),
    "tess_first": ("tess", "TESS · ext=1", 1),
    "tess_headers": ("tess", "TESS · image and header", 1),
    "tess_copy": ("tess", "TESS · read all pixels", 1),
    "flags": ("hst", "Hubble · count quality flags", 1),
    "crop": ("tess", "TESS · write a cutout cube", 1),
    "m13": ("m13", "M13 · five scaled images", 1),
    "stack": ("m13", "M13 · add and write", 1),
}
GROUPS = {t: v[0] for t, v in TASKS.items()}
BATCH = {t: v[2] for t, v in TASKS.items()}
FILES = {t: 1 if k == "chips" else COUNTS[k] for t, k in GROUPS.items()}
CALLS = {**FILES, "chips": 2}


def options(task):
    if task in COUNTS:
        return {}
    if task.endswith("_first"):
        return dict(ext=1)
    if task.endswith("_headers"):
        return dict(ext=1, header=True)
    require(task == "tess_copy", "plain image call")
    return dict(ext=1, memmap=False)
