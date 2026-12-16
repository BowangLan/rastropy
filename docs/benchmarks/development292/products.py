"""Validate FITS and YAML checksums before isolating creation metadata."""

import datetime
import hashlib
import io
import re
import warnings

from astropy.io import fits


def sha(data):
    return hashlib.sha256(data).hexdigest()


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
