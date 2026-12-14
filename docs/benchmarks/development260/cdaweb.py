"""Exercise the installed SunPy client with local file descriptions and no requests."""

import hashlib
import json
import sys
import warnings
from pathlib import Path

import astropy
import numpy as np
import sunpy
from astropy.time import Time
from astropy.utils import iers
from sunpy.net.cdaweb import cdaweb


def observe(client, payload):
    client._get_remote_files = lambda *_: payload
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            table = client._do_search(dict(dataset="offline", begin_time=None, end_time=None))
        except (ValueError, TypeError, KeyError) as exc:
            result = {"error": [type(exc).__name__, str(exc)]}
        else:
            result = {
                "type": type(table).__qualname__,
                "meta": table.meta,
                "columns": [
                    [
                        name,
                        type(col).__qualname__,
                        str(col.dtype),
                        list(col.shape),
                        str(col.unit),
                        col.description,
                        col.format,
                        col.meta,
                        hashlib.sha256(col.tobytes()).hexdigest(),
                    ]
                    for name, col in table.columns.items()
                ],
            }
    result["warnings"] = [[w.category.__name__, str(w.message)] for w in seen]
    return result


if __name__ == "__main__":
    iers.conf.auto_download = False
    assert astropy.__version__ == "7.2.4" and sunpy.__version__ == "8.0.1"
    assert cdaweb.Time is Time
    client = cdaweb.CDAWEBClient()
    fmt = "%Y-%m-%dT%H:%M:%S.%fZ"
    with np.load(sys.argv[1], allow_pickle=False) as values:
        starts = Time(values["mjd"], format="mjd", precision=6)
    ends = Time(starts.jd1, starts.jd2 + 1 / 86400, format="jd", precision=6)
    descriptions = [
        dict(StartTime=a, EndTime=b, Name=f"offline-{i}")
        for i, (a, b) in enumerate(
            zip(starts.strftime(fmt).tolist(), ends.strftime(fmt).tolist(), strict=True)
        )
    ]
    assert len(descriptions) == 4096
    invalid = [dict(item) for item in descriptions]
    invalid[2197]["EndTime"] = "2001-02-29T07:06:05.1Z"
    payloads = {
        "populated": {"FileDescription": descriptions},
        "invalid": {"FileDescription": invalid},
        "missing": {"FileDescription": [{}]},
        "empty": {"FileDescription": []},
        "absent": {},
    }
    original = json.dumps(payloads)
    saved = vars(Time)["strptime"]
    expected = {key: observe(client, value) for key, value in payloads.items()}
    assert "columns" in expected["populated"] and "columns" in expected["absent"]
    assert expected["invalid"]["error"][0] == "ValueError"
    assert expected["missing"]["error"][0] == "KeyError"
    assert expected["empty"]["error"][0] == "TypeError"
    assert original == json.dumps(payloads)
    import rastropy as r

    with r.capture_dispatch() as counts, r.accelerate_time_strings():
        actual = {key: observe(client, value) for key, value in payloads.items()}
    assert actual == expected and original == json.dumps(payloads)
    assert saved is vars(Time)["strptime"] and cdaweb.Time is Time
    assert counts["time.strptime", "rust", "repeated"] == 3
    print(
        json.dumps(
            {
                "sunpy": sunpy.__version__,
                "client_sha256": hashlib.sha256(Path(cdaweb.__file__).read_bytes()).hexdigest(),
                "astropy": astropy.__version__,
                "numpy": np.__version__,
                "payload_sha256": hashlib.sha256(original.encode()).hexdigest(),
                "dispatch": [[*k, v] for k, v in sorted(counts.items())],
                "same_outputs_and_unchanged_inputs": True,
                "outputs": actual,
            },
            indent=2,
        )
    )
