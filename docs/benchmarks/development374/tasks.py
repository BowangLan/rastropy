"""Image selections and method pairs for the file-handle comparison."""

from typing import NamedTuple

from docs.benchmarks.development373.inputs import names


class Task(NamedTuple):
    group: str
    indices: tuple[int, ...]
    title: str
    batch: int = 1


TASKS = {
    "horse": Task("horse", (0,), "Horsehead · primary image", 3),
    "hst_first": Task("hst", (1,), "Hubble · first science image", 2),
    "chips": Task("chips", (1, 4), "Hubble · both chips", 2),
    "wfc": Task("chips", (1, 2, 3, 4, 5, 6), "Hubble · six planes", 2),
    "jwst_first": Task("jwst", (1,), "JWST · science"),
    "jwst_pair": Task("jwst", (1, 2), "JWST · science and error"),
    "jwst_five": Task("jwst", (1, 2, 3, 4, 5), "JWST · all five planes"),
    "jwst_headers": Task("jwst", (1,), "JWST · image and header"),
    "tess_first": Task("tess", (1,), "TESS · science"),
    "tess_headers": Task("tess", (1,), "TESS · image and header"),
    "tess_copy": Task("tess", (1,), "TESS · copy all pixels"),
    "flags": Task("hst", (3,), "Hubble · count flags"),
    "crop": Task("tess", (1,), "TESS · write a cutout cube"),
    "m13": Task("m13", (0,), "M13 · convert five images"),
    "stack": Task("m13", (0,), "M13 · add and write"),
}
REGIONS = ("chips", "wfc", "jwst_pair", "jwst_five")
FILES = {t: len(names(task.group)) for t, task in TASKS.items()}
CALLS = {t: FILES[t] * len(task.indices) for t, task in TASKS.items()}
BATCH = {t: task.batch for t, task in TASKS.items()}
HEADERS = ("tess_headers", "jwst_headers")
