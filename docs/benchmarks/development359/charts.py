"""Check the interactive comparison against the 12-round batches."""

import argparse
import json
import re

from docs.benchmarks.development359.analysis import HERE, LABELS, SIZES, read, results


def data():
    groups = {}
    for tier, (size, bins, n, _) in SIZES.items():
        rows = []
        for case, m in results(read(tier)).items():
            if case == "survey":
                name = "Read FITS → write ECSV"
                detail = f"{size:,} spectra · {bins} " + ("bins" if bins > 1 else "bin")
            else:
                name = f"{LABELS[case]} · np.{case}"
                detail = f"{n:,} prepared residuals"
            rows.append(dict(name=name, detail=detail, **m))
        groups[tier] = rows
    return groups


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    payload = json.dumps(data(), indent=2, ensure_ascii=False, allow_nan=False)
    path = HERE / "compare.html"
    html, n = re.subn(
        r'(<script id="timings" type="application/json">).*?(</script>)',
        lambda match: match[1] + "\n" + payload + "\n" + match[2],
        path.read_text(),
        flags=re.S,
    )
    if n != 1:
        raise ValueError("Missing data block")
    if args.check:
        if html.encode() != path.read_bytes():
            raise ValueError("Stale study data")
    else:
        path.write_text(html)
