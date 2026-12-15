"""Compare selected science and classify every remaining raw checkpoint difference."""

import datetime
import hashlib
import io
import json
import re
import sys
import warnings
from collections import Counter
from pathlib import Path

import numpy as np
from astropy.io import fits

HERE = Path(__file__).resolve().parent


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def exact(a, b):
    return json.dumps(a, sort_keys=True, allow_nan=False) == json.dumps(
        b, sort_keys=True, allow_nan=False
    )


def canonical(data):
    return sha(json.dumps(data, sort_keys=True, allow_nan=False).encode())


def fits_check(d):
    fields = []
    stamps = set()
    position = 0
    with warnings.catch_warnings(), fits.open(io.BytesIO(d), memmap=False) as hdus:
        warnings.simplefilter("error")
        for i, hdu in enumerate(hdus):
            assert hdu.verify_checksum() == hdu.verify_datasum() == 1
            where = hdus.fileinfo(i)
            assert position == where["hdrLoc"]
            start = where["datLoc"]
            cards = []
            head = hdu.header
            if "CREATED" in head:
                stamps.add(
                    (head.get("EXTNAME"), head["CREATED"], head["CHECKSUM"], head["DATASUM"])
                )
            for j in range(position, start, 80):
                card = d[j : j + 80]
                key = card[:8].strip()
                if key == b"CREATED":
                    assert head.count("CREATED") == 1
                    datetime.datetime.fromisoformat(head["CREATED"])
                    cards.append((key, head.comments["CREATED"]))
                elif key in (b"CHECKSUM", b"DATASUM"):
                    k = key.decode()
                    assert head.count(k) == 1
                    assert re.fullmatch(
                        r"(?:HDU checksum|data unit checksum) updated "
                        r"\d{4}(-\d\d){2}T\d\d(:\d\d){2}",
                        head.comments[k],
                    ), head.comments[k]
                    cards.append((key, head["DATASUM"] if key == b"DATASUM" else "verified"))
                else:
                    cards.append(card)
            position = start + where["datSpan"]
            fields.append((cards, sha(d[start:position])))
    assert position == len(d)
    return fields, stamps


def yaml_check(d):
    body, checksum = d.rsplit(b"checksum: ", 1)
    assert hashlib.md5(body).hexdigest().encode() + b"\n" == checksum
    pattern = rb"(?m)^    date: '([^']+)'$"
    (date,) = re.findall(pattern, body)
    datetime.datetime.fromisoformat(date.decode())
    return re.sub(pattern, b"    date: <time>", body)


def products(files):
    fitsnames = {f"spectrum_analysis/pha_obs{n}.fits" for n in (23523, 23526, 23559, 23592)}
    yaml = "spectrum_analysis/spectrum_dataset.yaml"
    assert {k for k in files if k.startswith("spectrum_analysis/")} == fitsnames | {yaml}
    result = {yaml: yaml_check(files[yaml])}
    stamps = set()
    for name in sorted(fitsnames):
        result[name], seen = fits_check(files[name])
        stamps.update(seen)
    assert sum(len(result[name]) for name in fitsnames) == 112
    return result, stamps


def differences(a, b, path=()):
    assert type(a) is type(b), path
    if type(a) is dict:
        assert a.keys() == b.keys(), path
        for k in a:
            yield from differences(a[k], b[k], (*path, k))
    elif type(a) is list:
        for i, (x, y) in enumerate(zip(a, b, strict=True)):
            yield from differences(x, y, (*path, i))
    elif not exact(a, b):
        yield path, a, b


def lookup(root, path):
    for k in path:
        root = root[k]
    return root


def classify(doc, p, value, stamps):
    assert p[0] in {"raw_nested_volatile_provenance", "raw_excluded_name_metadata_provenance"}
    if p[-1] == "_name" or (type(p[-1]) is str and p[-1].endswith((".name", "._name"))):
        assert re.fullmatch(r"[A-Za-z0-9_-]{8}", value)
        return "generated name"
    if p[-3] in ("jd1", "jd2") and p[-2] == "NPY" and p[-1] in ("file", "sha256"):
        assert p[-6:-3] == ("stored_fields", 1, 1)
        assert lookup(doc, p[:-6])["class_name"] == "gammapy.utils.metadata.CreatorMetaData"
        assert lookup(doc, p[:-5])[1][0] == "date"
        return "creation " + p[-3]
    if len(p) == 4 and p[1].endswith(".metadata") and p[-1] == 1:
        pairs = lookup(doc, p[:-2])
        header = dict(pairs)
        key = pairs[p[-2]][0]
        assert key in ("CREATED", "CHECKSUM")
        assert tuple(header[k] for k in ("EXTNAME", "CREATED", "CHECKSUM", "DATASUM")) in stamps
        return key
    raise AssertionError(p)


def check_arrays(root, files, seen, selected, science=False):
    if type(root) is dict:
        if "NPY" in root:
            record = root["NPY"]
            key = "arrays/" + record["file"]
            d = files[key]
            assert record["file"] == record["sha256"] + ".npy"
            assert record["bytes"] == len(d) and sha(d) == record["sha256"]
            if key not in seen:
                f = io.BytesIO(d)
                a = np.load(f, allow_pickle=False)
                assert f.tell() == len(d)
                seen[key] = (a.dtype.str, list(a.shape), a.size)
            assert (root["dtype"], root["shape"]) == seen[key][:2]
            if science:
                selected.add(key)
        for k, v in root.items():
            check_arrays(v, files, seen, selected, science or k == "selected")
    elif type(root) is list:
        for v in root:
            check_arrays(v, files, seen, selected, science)


def worker(path, role):
    info = read(path / "identity.json")
    assert info["role"] == role and info["mode"] == "gate"
    assert info["source"] == read(HERE / "inputs.json")["spectral_analysis.py"][1]
    assert info["observer"] == sha((HERE / "capture.py").read_bytes())
    assert info["script"] == sha((HERE / "crab.py").read_bytes())
    assert info["libraries"]["astropy"] == "7.2.4" and info["libraries"]["gammapy"] == "2.2"
    assert (info["native"] is not None) == (role == "C")
    row = read(path / "outcome.json")
    assert row["role"] == role and row["mode"] == "gate"
    assert row["stats"] == [86.11856659141594, 8.19809348750123]
    assert row["checkpoints"] == sorted(map(int, read(HERE / "checkpoints.json")))
    assert len(row["plots"]) == 8 and len(row["warnings"]) == 107
    assert [e[0] for e in row["ticks"]] == list(range(107))
    assert not (path / "stderr.txt").read_bytes()
    stdout = (path / "stdout.txt").read_bytes()
    assert stdout
    for i, _, h in row["plots"]:
        assert sha((path / f"plot-{i:02}.png").read_bytes()) == h
    files = {str(p.relative_to(path)): p.read_bytes() for p in path.rglob("*") if p.is_file()}
    assert row["files"] == {
        k: sha(v) for k, v in files.items() if k.startswith("spectrum_analysis/")
    }
    science, stamps = products(files)
    seen = {}
    selected = set()
    known = read(HERE / "reference.json")
    assert len(known) == 19
    assert set(known) == {k for k in files if k.startswith("checkpoint-")}
    for k, digest in known.items():
        x = read(path / k)
        assert (
            canonical([x["index"], x["selected"], x["selected_object_identity_aliases"]]) == digest
        ), k
        assert not x["full_hidden_state_alias_WCS_graph_or_observer_purity_proved"]
        check_arrays(x, files, seen, selected)
    assert set(seen) == {k for k in files if k.startswith("arrays/")}
    assert len(selected) == 152 and sum(int(seen[k][2]) for k in selected) == 45144
    if role == "C":
        m = row["metadata"]
        assert m["hits"] > 0 and m["restored"] and not m["fallbacks"]
        assert row["calls"] == {"metadata.deepcopy|rust|": m["hits"]}
    else:
        assert not row["calls"] and row["metadata"] is None
    obs = {k: row[k] for k in ("plots", "checkpoints", "stats", "warnings", "render_warnings")}
    summary = dict(
        identity=info,
        calls=row["calls"],
        metadata=row["metadata"],
        peak_kib=row["peak_kib"],
        stdout=sha(stdout),
        selected=known,
        plots=row["plots"],
        stats=row["stats"],
        warnings=canonical([row["warnings"], row["render_warnings"]]),
        files=row["files"],
        raw_checkpoints={k: sha(files[k]) for k in known},
        science_arrays=sorted(selected),
    )
    return summary, science, stamps, obs


def compare(root):
    a, science, old, ref = worker(root / "A", "A")
    b, result, new, obs = worker(root / "C", "C")
    assert exact(ref, obs) and science == result and a["stdout"] == b["stdout"]
    assert b["identity"] == dict(a["identity"], role="C", native=b["identity"]["native"])
    assert a["science_arrays"] == b["science_arrays"]
    counts = Counter()
    for k in a["selected"]:
        x, y = read(root / "A" / k), read(root / "C" / k)
        for p, first, second in differences(x, y):
            label = classify(x, p, first, old)
            assert label == classify(y, p, second, new)
            counts[label] += 1
    return dict(
        stock=a,
        scoped=b,
        differences=counts,
        lock=sha((HERE / "consumer/uv.lock").read_bytes()),
        fits_hdus=sum(len(val) for key, val in science.items() if key.endswith(".fits")),
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable Python assertions")
    print(json.dumps(compare(Path(sys.argv[1])), sort_keys=True, indent=2, allow_nan=False))
