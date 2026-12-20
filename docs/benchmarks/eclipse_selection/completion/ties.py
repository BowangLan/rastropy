"""Lossless, ordered encoding for stars with more than 10,000 equal maxima."""

import base64
import lzma

import numpy as np
from astropy.timeseries import BoxLeastSquares

from benchmarks.keller_bls import BANDS, grid
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import SCIENCE, canonical, digest
from docs.benchmarks.eclipse_grid.worker import layout, outcome, snapshot
from docs.benchmarks.eclipse_selection import study

LIMIT = 10_000
CHUNK = 4096


def pack(array):
    raw = np.ascontiguousarray(array, dtype=np.uint8)
    blob = lzma.compress(raw, preset=1)
    return dict(xz=base64.b64encode(blob).decode("ascii"), sha256=digest(raw))


def unpack(doc, size):
    source = base64.b64decode(doc["xz"], validate=True)
    archive = lzma.LZMADecompressor(format=lzma.FORMAT_XZ, memlimit=32 << 20)
    raw = archive.decompress(source, max_length=size + 1)
    require(archive.eof and not archive.unused_data and len(raw) == size, "packed size")
    require(digest(raw) == doc["sha256"], "packed digest")
    return np.frombuffer(raw, dtype=np.uint8)


def tied_trials(band, result, ids):
    """Use the same two binary64 operations and final endpoint clamp as the frozen grid."""
    lo, hi, *_ = BANDS[band]
    freq = 1.0 / hi + ids * result["df"]
    return 1.0 / np.minimum(freq, 1.0 / lo)


def capture(model, t, result, indices, first_mask):
    """Save the actual Astropy mask for every maximum in the original grid order."""
    k = int(indices[0])
    size = (len(t) + 7) // 8
    rows = np.empty((len(indices), size), dtype=np.uint8)
    for j, i in enumerate(indices):
        mask = model.transit_mask(t, result.period[i], result.duration[i], result.transit_time[i])
        require(mask.dtype == np.bool_ and mask.shape == t.shape, "mask")
        if j == 0:
            require(np.array_equal(mask, first_mask), "first mask")
        rows[j] = np.packbits(mask, bitorder="little")
    return dict(
        first=dict(index=k, days=float(result.period[k]), mask=digest(first_mask)),
        count=len(indices),
        trials=pack(np.packbits(result.power == result.power[k], bitorder="little")),
        periods_sha256=digest(result.period[indices]),
        membership=pack(rows),
    )


def record(inputs, output, before):
    """Called after bridge.defined has checked all layouts, independence and power values."""
    model, t, x, p, w, df = inputs
    result, k, mask = output
    indices = np.flatnonzero(result.power == result.power[k])
    require(len(indices) and indices[0] == k, "first maximum")
    if len(indices) <= LIMIT:
        measured = outcome((*inputs, float(p[k]), None), output, before)
        for key in ("truth", "true", "recovered"):
            del measured[key]
        for item in measured["ties"]:
            del item["steps"]
        return measured

    require(before == snapshot(model, t, x, p, w), "input state")
    require(type(result.objective) is str and result.objective == "likelihood", "objective")
    require(type(mask) is np.ndarray and mask.shape == t.shape and mask.dtype == np.bool_, "mask")
    fields = {key: layout(result[key]) for key in SCIENCE} | {"mask": layout(mask)}
    require(fields["period"][-1] == before[0][1][2][-1], "grid")
    return dict(
        sizes=[len(t), len(p), len(w)],
        input_sha256=digest(np.stack([t, x])),
        state=digest(canonical(before[0])),
        layouts={key: v[:-1] for key, v in fields.items()},
        sha256={key: v[-1] for key, v in fields.items()},
        objective=result.objective,
        oversample=10,
        baseline_days=float(np.ptp(t)),
        widths=w.tolist(),
        df=float(df),
        winner=k,
        ties=capture(model, t, result, indices, mask),
        peak=float(result.power[k]),
        inside=int(mask.sum()),
    )


def indices(result):
    m = result["sizes"][1]
    data = result["ties"]
    if type(data) is list:
        require(0 < len(data) <= LIMIT, "ordinary tie count")
        return np.array([v["index"] for v in data], dtype=np.int64)
    require(type(data) is dict and LIMIT < data["count"] <= m, "large tie count")
    bits = np.unpackbits(unpack(data["trials"], (m + 7) // 8), bitorder="little")
    ids = np.flatnonzero(bits)
    require(len(ids) == data["count"] and ids[-1] < m, "index bitmap or padding")
    require(ids[0] == data["first"]["index"] == result["winner"], "first tied trial")
    return ids


def memberships(result):
    data = result["ties"]
    n = result["sizes"][0]
    stride = (n + 7) // 8
    rows = unpack(data["membership"], data["count"] * stride).reshape(-1, stride)
    if n % 8:
        require(not np.any(rows[:, -1] >> (n % 8)), "mask padding")
    first = np.unpackbits(rows[0], bitorder="little", count=n).astype(bool)
    require(digest(first) == data["first"]["mask"] == result["sha256"]["mask"], "first mask")
    return rows


def first_view(bands):
    """The original first-maximum and post-search code takes a list of ties."""
    return {
        key: (value | {"ties": [value["ties"]["first"]]}) if type(value["ties"]) is dict else value
        for key, value in bands.items()
    }


def decide(bands, signal):
    """Only multiplicity and distance to any equal peak depend on the remaining ties."""
    result = study.decide(first_view(bands), signal)
    peak = bands[result["selected"]]["peak"]
    for key, b in bands.items():
        data = b["ties"]
        if type(data) is dict and b["peak"] == peak:
            result["maxima"] += data["count"] - 1
            if signal is not None:
                p = tied_trials(key, b, indices(b))
                offset = np.abs(1.0 / p - 1.0 / signal["period"]) / b["df"]
                result["closest_tied_steps"] = min(
                    result["closest_tied_steps"], float(offset.min())
                )
    return result


def check_science(science, series, meta):
    bands = science["bands"]
    if not any(type(v["ties"]) is dict for v in bands.values()):
        study.check_science(science, series, meta)
        return
    require(meta["info"]["eligible"] and canonical(meta) == canonical(science["inputs"]), "input")
    require(set(bands) == set(study.BANDS), "bands")
    for key, b in first_view(bands).items():
        study.check_band(key, b, series)
    expected = decide(bands, meta["injection"])
    require(canonical(science["decision"]) == canonical(expected), "decision")


def check_large(series, band, result, ids, refit):
    """Independently reconstruct the periods, all tied fits and every membership bit."""
    data = result["ties"]
    p = tied_trials(band, result, ids)
    require(digest(p) == data["periods_sha256"], "tied periods")
    packed = memberships(result)
    if not refit:
        return
    model = BoxLeastSquares(series.time, series.flux)
    _, widths, _ = grid(band, 0.0005)
    for lo in range(0, len(ids), CHUNK):
        trial = p[lo : lo + CHUNK]
        fit = model.power(trial, widths, method="fast", objective="likelihood", oversample=10)
        require(np.all(fit.power == result["peak"]), "tied power")
        hp = trial[:, None] * 0.5
        x = series.time[None, :] - fit.transit_time[:, None]
        masks = np.abs((x + hp) % trial[:, None] - hp) < fit.duration[:, None] * 0.5
        rows = np.packbits(masks, bitorder="little", axis=1)
        require(np.array_equal(rows, packed[lo : lo + len(trial)]), "tied memberships")
